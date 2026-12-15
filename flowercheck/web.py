"""Веб-панель аналитики заказов: выручка, статусы, популярные позиции, заказы на сегодня.

Запускается вместе с ботом (порт WEB_PORT, по умолчанию 8080) или отдельно:
    python -m flowercheck.web
и открывается в браузере: http://127.0.0.1:8080

Вход — по логину и паролю сотрудника (JWT, см. auth.py), права зависят от роли:
флорист видит заказы, менеджер — ещё и выручку с выгрузкой, администратор — ещё и сотрудников.
Защитный слой (заголовки, проверка входных данных, CSRF) — в security.py.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

import aiohttp
from aiohttp import web

from html import escape

from .ai import AIUnavailable, QwenAnalyst, summary
from .auth import USER, Auth, public, requires
from .config import Config, load_config
from .invoice_pdf import CURRENCY
from .security import (CLIENT_MAX_SIZE, JSON_BODY, ApiError, apply_headers, input_guard, json_response,
                       origin_guard, security_headers)
from .storage import STATUSES, OrderStore, StatusConflict, delivery_slot
from .users import can
from .validation import AnalyzeIn, FieldErrors, PaidChange, StatusChange
from .whatsapp import normalize_phone, wa_link

log = logging.getLogger("flowercheck.web")
STATIC = Path(__file__).resolve().parent / "static"
AUTH = web.AppKey("auth", Auth)
PERIODS = {"today": 0, "7": 6, "30": 29, "90": 89}
PERIOD_LABELS = {"today": "сегодня", "7": "7 дней", "30": "30 дней", "90": "90 дней", "all": "всё время"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def period_range(value: str | None, today: date | None = None) -> tuple[date | None, date]:
    """«today» / «7» / «30» / «90» / «all» → (начало, конец) включительно."""
    today = today or date.today()
    if value == "all":
        return None, today
    return today - timedelta(days=PERIODS.get(value or "30", 29)), today


def order_json(order: dict, history: list[dict] | None = None) -> dict:
    o = order["order"]
    ddmm, hhmm = delivery_slot(order)
    data = {
        "id": order["id"],
        "created_at": order["created_at"].isoformat(timespec="minutes"),
        "customer": order["customer"] or "",
        "phone": o.get("customer_phone") or "",
        "recipient": " ".join(x for x in (o.get("recipient_name"), o.get("recipient_phone")) if x),
        "total": order["total"],
        "status": order["status"],
        "status_label": STATUSES[order["status"]],
        "paid": order["paid"],
        "address": o.get("delivery_address") or "",
        "delivery_time": o.get("delivery_time") or "",
        "slot": " ".join(x for x in (ddmm, hhmm) if x),
        "card_text": o.get("card_text") or "",
        "comment": o.get("comment") or "",
        "whatsapp": _whatsapp(order) or "",
        "lines": [{"name": l["name"], "quantity": l["quantity"], "unit": l.get("unit", "шт"),
                   "price": l.get("price"), "amount": l.get("amount")} for l in order["lines"]],
    }
    if history is not None:
        data["history"] = [{
            "field": h["field"],
            "value": STATUSES.get(h["value"], h["value"]) if h["field"] == "status"
            else ("оплачен" if h["value"] == "1" else "не оплачен"),
            "raw": h["value"],  # ключ статуса или 1/0: сайт переводит его на язык сотрудника
            "at": h["changed_at"].isoformat(timespec="minutes"),
            "by": h["changed_by"] or "",
        } for h in history]
    return data


def _whatsapp(order: dict) -> str | None:
    """Ссылка «Написать клиенту в WhatsApp» — только если в заказе есть похожий на телефон номер."""
    phone = order["order"].get("customer_phone")
    if not normalize_phone(phone):
        return None
    name = order["customer"]
    return wa_link(phone, f"Здравствуйте{', ' + name if name else ''}! Пишу по вашему заказу №{order['id']}.")


class TelegramNotifier:
    """Смены статусов на сайте приходят в Telegram — автору заказа и в общий чат, как из бота."""

    def __init__(self, token: str, shop_chat_id: int | None):
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self.shop_chat_id = shop_chat_id

    async def send(self, order: dict, text: str):
        targets = {order["chat_id"], self.shop_chat_id} - {None}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                for chat in targets:
                    async with s.post(self._url, json={"chat_id": chat, "text": text, "parse_mode": "HTML"}) as r:
                        if r.status != 200:
                            log.warning("Telegram не принял уведомление в чат %s: %s", chat, r.status)
        except (aiohttp.ClientError, TimeoutError) as e:  # нет интернета — статус всё равно сохранён
            log.warning("Не удалось отправить уведомление в Telegram: %s", type(e).__name__)


def _form(model, data):
    try:
        return model.parse(data)
    except FieldErrors as e:
        raise ApiError(422, "Проверьте данные", "validation", fields=e.fields)


def make_app(store: OrderStore, auth: Auth, notifier: TelegramNotifier | None = None,
             analyst: QwenAnalyst | None = None) -> web.Application:
    """Порядок middleware важен: заголовки и ошибки → проверка ввода → Origin → вход и права."""
    ai_busy = asyncio.Lock()  # модель на видеокарте одна — анализы по очереди
    background: set[asyncio.Task] = set()

    def tell(order: dict, text: str):
        if notifier:
            task = asyncio.create_task(notifier.send(order, text))
            background.add(task)
            task.add_done_callback(background.discard)

    def page(name: str, rule):
        async def handler(_):
            return web.FileResponse(STATIC / name)
        return rule(handler)

    @requires("analytics:read")
    async def stats(request):
        start, end = period_range(request.query.get("period"))
        data = await asyncio.to_thread(store.analytics, start, end)
        return json_response({**data, "currency": CURRENCY["symbol"]})

    @requires("orders:read")
    async def orders(request):
        start, end = period_range(request.query.get("period"))
        rows = await asyncio.to_thread(store.between, start, end)
        return json_response([order_json(o) for o in rows])

    @requires("orders:read")
    async def today(_):
        rows = await asyncio.to_thread(store.for_day, date.today())
        return json_response([order_json(o) for o in rows])

    @requires("orders:read")
    async def one(request):
        order_id = int(request.match_info["id"])  # маршрут пропускает только цифры
        order = await asyncio.to_thread(store.get, order_id)
        if order is None:
            raise ApiError(404, f"Заказа №{order_id} нет", "not_found")
        return json_response(order_json(order, await asyncio.to_thread(store.history, order_id)))

    @requires("orders:read")
    async def board(request):
        days = {"1": 1, "7": 7, "30": 30}.get(request.query.get("days", "7"), 7)
        rows = await asyncio.to_thread(store.board, days)
        return json_response([order_json(o) for o in rows])

    def _order_id(request) -> int:
        return int(request.match_info["id"])  # маршрут пропускает только цифры

    @requires("orders:update")
    async def change_status(request):
        data = _form(StatusChange, request[JSON_BODY])
        user = request[USER]
        if "cancelled" in (data.status, data.expected) and not can(user.role, "orders:cancel"):
            raise ApiError(403, "Отменить заказ или вернуть отменённый может только менеджер", "forbidden")
        if data.status == data.expected:
            raise ApiError(400, "Заказ уже в этом статусе", "same_status")
        try:
            order = await asyncio.to_thread(store.set_status, _order_id(request), data.status,
                                            f"{user.full_name} (сайт)", expected=data.expected)
        except KeyError:
            raise ApiError(404, "Заказ не найден", "not_found")
        except StatusConflict as e:
            raise ApiError(409, f"Заказ уже передвинули: сейчас «{STATUSES[e.order['status']]}»", "conflict",
                           order=order_json(e.order))
        tell(order, f"№{order['id']} · {escape(order['customer'] or '—')} → <b>{STATUSES[order['status']]}</b>"
                    f" ({escape(user.full_name)}, сайт)")
        return json_response(order_json(order, await asyncio.to_thread(store.history, order["id"])))

    @requires("orders:update")
    async def change_paid(request):
        data = _form(PaidChange, request[JSON_BODY])
        user = request[USER]
        try:
            order = await asyncio.to_thread(store.set_paid, _order_id(request), data.paid, f"{user.full_name} (сайт)")
        except KeyError:
            raise ApiError(404, "Заказ не найден", "not_found")
        tell(order, f"№{order['id']} · {escape(order['customer'] or '—')} — "
                    f"{'💰 оплачен' if order['paid'] else 'оплата снята'} ({escape(user.full_name)}, сайт)")
        return json_response(order_json(order, await asyncio.to_thread(store.history, order["id"])))

    @requires("ai:analyze")
    async def ai_status(_):
        if analyst is None:
            return json_response({"ready": False, "reason": "ИИ-анализ выключен"})
        return json_response(await analyst.status())

    @requires("ai:analyze")
    async def ai_analyze(request):
        if analyst is None:
            raise ApiError(503, "ИИ-анализ выключен", "ai_off")
        data = _form(AnalyzeIn, request[JSON_BODY] or {})
        if ai_busy.locked():
            raise ApiError(429, "Модель уже готовит анализ — подождите несколько секунд", "ai_busy")
        async with ai_busy:
            start, end = period_range(data.period)
            stats = await asyncio.to_thread(store.analytics, start, end)
            if not stats["kpi"]["orders"]:
                raise ApiError(400, "За этот период нет заказов — анализировать нечего", "no_data")
            text = summary(stats, CURRENCY["symbol"], PERIOD_LABELS[data.period])
            chunks = analyst.analyze(text) if data.lang == "ru" else analyst.analyze(text, data.lang)
            try:
                first = await anext(chunks)  # ошибку Ollama показываем обычным JSON, пока ответ не начат
            except AIUnavailable as e:
                raise ApiError(503, str(e), "ai_unavailable")
            except StopAsyncIteration:
                first = ""
            response = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8",
                                                   "X-Accel-Buffering": "no"})
            apply_headers(response, request)
            await response.prepare(request)
            await response.write(first.encode())
            try:
                async for piece in chunks:
                    await response.write(piece.encode())
            except AIUnavailable as e:
                await response.write(f"\n\n⚠ {e}".encode())
            await response.write_eof()
            return response

    @requires("orders:export")
    async def export(_):
        body = await asyncio.to_thread(store.export_bytes)
        name = f"orders_{datetime.now():%Y-%m-%d}.csv"
        return web.Response(body=body, content_type="text/csv", charset="utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{name}"'})

    app = web.Application(middlewares=[security_headers, input_guard, origin_guard, auth.middleware],
                          client_max_size=CLIENT_MAX_SIZE)
    app[AUTH] = auth
    app.add_routes([
        web.get("/", page("dashboard.html", requires("orders:read", page=True))),
        web.get("/board", page("board.html", requires("orders:read", page=True))),
        web.get("/login", page("login.html", public)),
        web.get("/register", page("register.html", public)),
        web.get("/admin/users", page("users.html", requires("users:manage", page=True))),
        web.static("/static", STATIC / "assets", follow_symlinks=False),
        *auth.routes(),
        web.get("/api/stats", stats),
        web.get("/api/orders", orders),
        web.get("/api/today", today),
        web.get(r"/api/orders/{id:\d{1,9}}", one),
        web.get("/api/board", board),
        web.post(r"/api/orders/{id:\d{1,9}}/status", change_status),
        web.post(r"/api/orders/{id:\d{1,9}}/paid", change_paid),
        web.get("/api/ai/status", ai_status),
        web.post("/api/ai/analyze", ai_analyze),
        web.get("/export.csv", export),
    ])
    return app


async def start_dashboard(store: OrderStore, config: Config) -> web.AppRunner | None:
    """Запускает панель в том же процессе (для бота). Возвращает runner или None, если панель выключена."""
    if not config.web_port:
        return None
    try:
        auth = Auth.from_config(config, me_extra=lambda: {"currency": CURRENCY["symbol"]})
    except ValueError as e:  # слишком короткий JWT_SECRET
        log.error("Панель не запущена: %s", e)
        return None
    if config.web_host not in LOCAL_HOSTS and config.cookie_secure not in ("1", "true", "yes"):
        log.warning("Панель открыта в сети по HTTP: пароли и токены идут открытым текстом. "
                    "Для работы вне магазина поставьте HTTPS-прокси и COOKIE_SECURE=1")
    notifier = TelegramNotifier(config.telegram_token, config.shop_chat_id) if config.telegram_token else None
    analyst = QwenAnalyst(config.ollama_url, config.qwen_model)
    runner = web.AppRunner(make_app(store, auth, notifier, analyst), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, config.web_host, config.web_port).start()
    except OSError as e:
        log.error("Панель не запущена: порт %s занят (%s). Укажите другой WEB_PORT", config.web_port, e)
        await runner.cleanup()
        return None
    shown = "127.0.0.1" if config.web_host in ("0.0.0.0", "::") else config.web_host
    log.info("📊 Панель аналитики: http://%s:%s", shown, config.web_port)
    if await asyncio.to_thread(auth.users.count) == 0:
        log.info("Сотрудников ещё нет: откройте http://127.0.0.1:%s/register — первый станет администратором",
                 config.web_port)
    return runner


async def _serve():
    config = load_config()
    from .service import load_shop  # валюта магазина из shop.json
    load_shop(config.shop_file)
    store = OrderStore(config.database_url or config.db_path)
    log.info("База заказов: %s", "PostgreSQL" if store.db.postgres else config.db_path)
    runner = await start_dashboard(store, config)
    if runner is None:
        raise SystemExit(1)
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(_serve())
    except KeyboardInterrupt:
        pass
