"""Веб-панель аналитики заказов: выручка, статусы, популярные позиции, заказы на сегодня.

Запускается вместе с ботом (порт WEB_PORT, по умолчанию 8080) или отдельно:
    python -m flowercheck.web
и открывается в браузере: http://127.0.0.1:8080

Панель только читает базу. По умолчанию она доступна лишь с этого компьютера;
чтобы открыть её с телефона в сети магазина, укажите WEB_HOST=0.0.0.0 и WEB_PASSWORD.
"""

import asyncio
import base64
import hmac
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from aiohttp import web

from .config import Config, load_config
from .invoice_pdf import CURRENCY
from .storage import STATUSES, OrderStore, delivery_slot
from .whatsapp import normalize_phone, wa_link

log = logging.getLogger("flowercheck.web")
PAGE = Path(__file__).resolve().parent / "static" / "dashboard.html"
PERIODS = {"today": 0, "7": 6, "30": 29, "90": 89}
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


def make_app(store: OrderStore, password: str | None = None) -> web.Application:
    @web.middleware
    async def guard(request: web.Request, handler):
        if password and not _authorized(request.headers.get("Authorization", ""), password):
            return web.Response(status=401, text="Нужен пароль панели",
                                headers={"WWW-Authenticate": 'Basic realm="Florachek", charset="UTF-8"'})
        response = await handler(request)
        response.headers["Cache-Control"] = "no-store"  # в панели персональные данные клиентов
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    async def page(_):
        return web.FileResponse(PAGE)

    async def stats(request):
        start, end = period_range(request.query.get("period"))
        data = await asyncio.to_thread(store.analytics, start, end)
        return web.json_response({**data, "currency": CURRENCY["symbol"]})

    async def orders(request):
        start, end = period_range(request.query.get("period"))
        rows = await asyncio.to_thread(store.between, start, end)
        return web.json_response([order_json(o) for o in rows])

    async def today(_):
        rows = await asyncio.to_thread(store.for_day, date.today())
        return web.json_response([order_json(o) for o in rows])

    async def one(request):
        try:
            order_id = int(request.match_info["id"])
        except ValueError:
            raise web.HTTPNotFound()
        order = await asyncio.to_thread(store.get, order_id)
        if order is None:
            raise web.HTTPNotFound()
        return web.json_response(order_json(order, await asyncio.to_thread(store.history, order_id)))

    async def export(_):
        path = store.path.parent / "orders_export.csv"
        await asyncio.to_thread(store.export_csv, path)
        name = f"orders_{datetime.now():%Y-%m-%d}.csv"
        return web.FileResponse(path, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    app = web.Application(middlewares=[guard])
    app.add_routes([
        web.get("/", page),
        web.get("/api/stats", stats),
        web.get("/api/orders", orders),
        web.get("/api/today", today),
        web.get("/api/orders/{id}", one),
        web.get("/export.csv", export),
    ])
    return app


def _authorized(header: str, password: str) -> bool:
    """HTTP Basic: логин любой, проверяется только пароль (сравнение за постоянное время)."""
    if not header.startswith("Basic "):
        return False
    try:
        _, _, given = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    return hmac.compare_digest(given.encode(), password.encode())


async def start_dashboard(store: OrderStore, config: Config) -> web.AppRunner | None:
    """Запускает панель в том же процессе (для бота). Возвращает runner или None, если панель выключена."""
    if not config.web_port:
        return None
    if config.web_host not in LOCAL_HOSTS and not config.web_password:
        log.error("Панель не запущена: WEB_HOST=%s открывает её в сети — задайте WEB_PASSWORD", config.web_host)
        return None
    runner = web.AppRunner(make_app(store, config.web_password), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, config.web_host, config.web_port).start()
    except OSError as e:
        log.error("Панель не запущена: порт %s занят (%s). Укажите другой WEB_PORT", config.web_port, e)
        await runner.cleanup()
        return None
    shown = "127.0.0.1" if config.web_host in ("0.0.0.0", "::") else config.web_host
    log.info("📊 Панель аналитики: http://%s:%s", shown, config.web_port)
    return runner


async def _serve():
    config = load_config()
    from .service import load_shop  # валюта магазина из shop.json
    load_shop(config.shop_file)
    runner = await start_dashboard(OrderStore(config.db_path), config)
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
