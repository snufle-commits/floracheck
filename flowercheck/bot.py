"""Telegram-бот «Флорачек».

Флорист отправляет голосовое (или текст) с заказом → бот показывает черновик
счёта → флорист подтверждает или правит голосом → бот присылает PDF-счёт
с QR-кодом, сообщение для клиента, сборочный лист и карточку курьеру.

Дальше заказ живёт карточкой со статусом: флористы двигают его кнопками
(Собирается → Готов → У курьера → Выполнен), отмечают оплату, а общий чат
магазина видит новые заказы и все изменения. Менеджеру доступны отчёт и выгрузка.
"""

import asyncio
import logging
import tempfile
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup,
                           Message, User)

from .invoice_pdf import rub
from .models import Invoice
from .service import FlowerCheck
from .storage import ACTIVE, STATUSES, StatusConflict, next_status, prev_status
from .stt import SpeechUnavailable
from .web import start_dashboard
from .whatsapp import fits, normalize_phone, wa_link
from .texts import (assembly_message, client_message, courier_message, draft_message, order_card,
                    orders_list, report_message)

log = logging.getLogger("flowercheck")
public = Router()  # доступно всем: /id
router = Router()  # сотрудникам магазина
guest = Router()  # всем остальным — отказ
app: FlowerCheck  # создаётся в main()


@dataclass
class Draft:
    invoice: Invoice
    transcript: str


# Черновики по чатам. Для прототипа хватает памяти процесса.
drafts: dict[int, Draft] = {}
finalizing: set[int] = set()  # чаты, где счёт формируется прямо сейчас

PRIVATE = F.chat.type == ChatType.PRIVATE  # заказы принимаем только в личке, не в общем чате

DRAFT_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="✅ Выставить счёт", callback_data="confirm"),
    InlineKeyboardButton(text="❌ Отменить", callback_data="cancel"),
]])

# Фильтры списка /orders: ключ → (подпись, аргументы для store.list_orders)
FILTERS = {
    "active": ("В работе", {"statuses": ACTIVE}),
    "new": (STATUSES["new"], {"statuses": ("new",)}),
    "assembling": (STATUSES["assembling"], {"statuses": ("assembling",)}),
    "ready": (STATUSES["ready"], {"statuses": ("ready",)}),
    "courier": (STATUSES["courier"], {"statuses": ("courier",)}),
    "unpaid": ("❗ Не оплачены", {"unpaid": True}),
    "all": ("Все", {}),
}

HELP = (
    "🌷 <b>Флорачек</b> — счета для цветочного магазина голосом.\n\n"
    "Надиктуйте заказ голосовым в личке бота, например:\n"
    "<i>«Счёт для Анны: пятнадцать красных роз, три эвкалипта, крафт. Доставка на Ленина 5, "
    "квартира 12, завтра к шести вечера. Открытка: с днём рождения, мама»</i>\n\n"
    "Цены называть не нужно — они берутся из прайса.\n"
    "Пока черновик не подтверждён, любое сообщение считается правкой: "
    "<i>«не пятнадцать, а семнадцать роз»</i>, <i>«убери ленту»</i>.\n\n"
    "<b>Заказы</b>\n"
    "/today — что выдать сегодня, по времени доставки\n"
    "/orders — заказы в работе с фильтрами по статусам\n"
    "/order 12 — карточка заказа №12\n\n"
    "<b>Менеджеру</b>\n"
    "/report — выручка, статусы, неоплаченные\n"
    "/export — все заказы файлом для Excel\n\n"
    "/price — прайс · /id — ваш Telegram-ID · /help — эта подсказка"
)


# --- доступ -----------------------------------------------------------------------------

class StaffOnly(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return user is not None and app.config.is_staff(user.id)


class NotStaff(StaffOnly):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return not await super().__call__(event)


router.message.filter(StaffOnly())
router.callback_query.filter(StaffOnly())
guest.message.filter(NotStaff())
guest.callback_query.filter(NotStaff())


def who(user: User | None) -> str | None:
    return user.full_name if user else None


@public.message(Command("id"))
async def cmd_id(message: Message):
    text = f"Ваш Telegram-ID: <code>{message.from_user.id}</code>"
    if message.chat.type != ChatType.PRIVATE:
        text += f"\nID этого чата: <code>{message.chat.id}</code> — его указывают в SHOP_CHAT_ID"
    await message.answer(text)


@guest.message(PRIVATE)
async def no_access(message: Message):
    await message.answer("Этот бот работает только для сотрудников магазина.\n"
                         f"Попросите менеджера добавить ваш ID: <code>{message.from_user.id}</code>")


@guest.callback_query()
async def no_access_button(callback: CallbackQuery):
    await callback.answer("Нет доступа", show_alert=True)


# --- карточки и списки заказов ---------------------------------------------------------

def card_keyboard(order: dict) -> InlineKeyboardMarkup:
    oid, rows, step = order["id"], [], []
    nxt, prv = next_status(order), prev_status(order)
    if nxt:
        step.append(InlineKeyboardButton(text=f"→ {STATUSES[nxt]}", callback_data=f"st:{oid}:{nxt}"))
    if prv:
        step.append(InlineKeyboardButton(text="↩️ Назад", callback_data=f"st:{oid}:{prv}"))
    if step:
        rows.append(step)
    rows.append([
        InlineKeyboardButton(text="↩️ Снять оплату" if order["paid"] else "💰 Оплачен",
                             callback_data=f"pay:{oid}:{0 if order['paid'] else 1}"),
        InlineKeyboardButton(text="🔄 Обновить", callback_data=f"ref:{oid}"),
    ])
    if order["status"] in ACTIVE:
        rows.append([InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"st:{oid}:cancelled")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def list_keyboard(orders: list[dict], active_filter: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if active_filter is not None:
        buttons = [InlineKeyboardButton(text=("• " if key == active_filter else "") + label,
                                        callback_data=f"flt:{key}")
                   for key, (label, _) in FILTERS.items()]
        rows += [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    numbers = [InlineKeyboardButton(text=f"№{o['id']}", callback_data=f"open:{o['id']}") for o in orders[:20]]
    rows += [numbers[i:i + 5] for i in range(0, len(numbers), 5)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def card_text(order: dict) -> str:
    history = await asyncio.to_thread(app.store.history, order["id"])
    return order_card(order, history[-1] if history else None)


async def notify(bot: Bot, order: dict, text: str, exclude_chat: int | None, with_card: bool = False):
    """Сообщает об изменении автору заказа и в общий чат магазина (кроме чата, где нажали)."""
    targets = {order["chat_id"], app.config.shop_chat_id} - {None, exclude_chat}
    for chat in targets:
        try:
            if with_card:
                await bot.send_message(chat, text + "\n\n" + await card_text(order),
                                       reply_markup=card_keyboard(order))
            else:
                await bot.send_message(chat, text)
        except TelegramAPIError as e:  # бота удалили из чата, чат не существует и т. п.
            log.warning("Не удалось отправить уведомление в чат %s: %s", chat, e)


async def show_list(message: Message, filter_key: str, edit: bool = False):
    label, kwargs = FILTERS[filter_key]
    orders = await asyncio.to_thread(app.store.list_orders, **kwargs)
    text = orders_list(f"Заказы: {label}", orders)
    markup = list_keyboard(orders, filter_key)
    if edit:
        try:
            await message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest:  # «message is not modified» — ничего не поменялось
            pass
    else:
        await message.answer(text, reply_markup=markup)


@router.message(Command("today"))
async def cmd_today(message: Message):
    today = date.today()
    orders = await asyncio.to_thread(app.store.for_day, today)
    await message.answer(orders_list(f"Заказы на сегодня, {today:%d.%m}", orders),
                         reply_markup=list_keyboard(orders))


@router.message(Command("orders"))
async def cmd_orders(message: Message):
    await show_list(message, "active")


@router.callback_query(F.data.startswith("flt:"))
async def on_filter(callback: CallbackQuery):
    key = callback.data.split(":", 1)[1]
    if key in FILTERS:
        await show_list(callback.message, key, edit=True)
    await callback.answer()


@router.message(Command("order"))
async def cmd_order(message: Message, command: CommandObject):
    arg = (command.args or "").strip().lstrip("№")
    if not arg.isdigit():
        await message.answer("Укажите номер: <code>/order 12</code>")
        return
    order = await asyncio.to_thread(app.store.get, int(arg))
    if order is None:
        await message.answer(f"Заказа №{arg} нет.")
        return
    await message.answer(await card_text(order), reply_markup=card_keyboard(order))


@router.callback_query(F.data.startswith("open:"))
async def on_open(callback: CallbackQuery):
    order = await asyncio.to_thread(app.store.get, int(callback.data.split(":")[1]))
    if order is None:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    await callback.message.answer(await card_text(order), reply_markup=card_keyboard(order))
    await callback.answer()


async def refresh_card(callback: CallbackQuery, order: dict):
    try:
        await callback.message.edit_text(await card_text(order), reply_markup=card_keyboard(order))
    except TelegramBadRequest:
        pass


@router.callback_query(F.data.startswith("ref:"))
async def on_refresh(callback: CallbackQuery):
    order = await asyncio.to_thread(app.store.get, int(callback.data.split(":")[1]))
    if order:
        await refresh_card(callback, order)
    await callback.answer("Обновлено")


@router.callback_query(F.data.startswith("st:"))
async def on_status(callback: CallbackQuery, bot: Bot):
    _, oid, status = callback.data.split(":")
    order = await asyncio.to_thread(app.store.get, int(oid))
    if order is None or status not in STATUSES:
        await callback.answer("Заказ не найден", show_alert=True)
        return
    if status == "cancelled" and not app.config.is_manager(callback.from_user.id):
        await callback.answer("Отменить заказ может только менеджер", show_alert=True)
        return
    # Карточка могла устареть: кто-то уже передвинул заказ в другом чате
    if status not in {next_status(order), prev_status(order), "cancelled"} or status == order["status"]:
        await refresh_card(callback, order)
        await callback.answer("Статус уже изменили — карточка обновлена", show_alert=True)
        return
    try:  # статус проверяется и меняется атомарно: заказ могли передвинуть на сайте секунду назад
        order = await asyncio.to_thread(app.store.set_status, order["id"], status, who(callback.from_user),
                                        expected=order["status"])
    except StatusConflict as e:
        await refresh_card(callback, e.order)
        await callback.answer("Статус уже изменили — карточка обновлена", show_alert=True)
        return
    await refresh_card(callback, order)
    await callback.answer(STATUSES[status])
    await notify(bot, order, f"№{order['id']} · {escape(order['customer'] or '—')} → <b>{STATUSES[status]}</b>"
                             f" ({escape(who(callback.from_user) or '')})", exclude_chat=callback.message.chat.id)


@router.callback_query(F.data.startswith("pay:"))
async def on_paid(callback: CallbackQuery, bot: Bot):
    _, oid, value = callback.data.split(":")
    order = await asyncio.to_thread(app.store.set_paid, int(oid), value == "1", who(callback.from_user))
    await refresh_card(callback, order)
    mark = "💰 оплачен" if order["paid"] else "оплата снята"
    await callback.answer(mark)
    await notify(bot, order, f"№{order['id']} · {escape(order['customer'] or '—')} — {mark}"
                             f" ({escape(who(callback.from_user) or '')})", exclude_chat=callback.message.chat.id)


@router.message(Command("report"))
async def cmd_report(message: Message):
    if not app.config.is_manager(message.from_user.id):
        await message.answer("Отчёт доступен только менеджеру.")
        return
    rep = await asyncio.to_thread(app.store.report, date.today())
    await message.answer(report_message(rep))


@router.message(Command("export"))
async def cmd_export(message: Message):
    if not app.config.is_manager(message.from_user.id):
        await message.answer("Выгрузка доступна только менеджеру.")
        return
    path = app.config.out_dir / f"orders_{date.today():%Y-%m-%d}.csv"
    await asyncio.to_thread(app.store.export_csv, path)
    await message.answer_document(FSInputFile(path), caption="Все заказы — откройте в Excel.")


# --- приём заказа ----------------------------------------------------------------------

@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message):
    await message.answer(HELP)


@router.message(Command("price"))
async def cmd_price(message: Message):
    lines = ["<b>Прайс</b>"]
    for p in app.catalog.products:
        lines.append(f"• {escape(p.name)} — {rub(p.price)} / {p.unit}")
    await message.answer("\n".join(lines))


async def _voice_to_text(message: Message, bot: Bot) -> str | None:
    media = message.voice or message.audio
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "voice.ogg"
        await bot.download(media, destination=path)
        try:
            return await asyncio.to_thread(app.speech_to_text, path)
        except SpeechUnavailable as e:
            await message.answer(f"Распознавание речи недоступно: {e}. Пока можно писать заказ текстом.")
            return None


async def _handle_text(message: Message, text: str):
    chat_id = message.chat.id
    status = await message.answer("⏳ Разбираю заказ…")
    try:
        if chat_id in drafts:
            draft = drafts[chat_id]
            invoice = await asyncio.to_thread(app.correct, draft.invoice.order, text)
            draft.invoice = invoice
            draft.transcript += f"\n✏️ {text}"
        else:
            invoice = await asyncio.to_thread(app.draft, text)
            draft = Draft(invoice=invoice, transcript=text)
            drafts[chat_id] = draft
    except Exception:
        log.exception("Не удалось разобрать заказ")
        await status.edit_text("😔 Не получилось разобрать заказ. Попробуйте сказать ещё раз.")
        return

    if not invoice.lines:
        drafts.pop(chat_id, None)
        await status.edit_text(f"🎙 <i>{escape(text)}</i>\n\nНе нашёл в сообщении ни одной позиции. "
                               "Назовите цветы и количество.")
        return
    await status.edit_text(draft_message(invoice, draft.transcript), reply_markup=DRAFT_KEYBOARD)


@router.message(PRIVATE, F.voice | F.audio)
async def on_voice(message: Message, bot: Bot):
    await bot.send_chat_action(message.chat.id, "typing")
    text = await _voice_to_text(message, bot)
    if text is None:
        return
    if not text:
        await message.answer("Не расслышал 🙉 Попробуйте записать ещё раз.")
        return
    await _handle_text(message, text)


@router.message(PRIVATE, F.text & ~F.text.startswith("/"))
async def on_text(message: Message):
    await _handle_text(message, message.text)


@router.callback_query(F.data == "cancel")
async def on_cancel(callback: CallbackQuery):
    drafts.pop(callback.message.chat.id, None)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("Черновик отменён. Надиктуйте новый заказ.")
    await callback.answer()


def whatsapp_keyboard(invoice: Invoice, shop: dict) -> InlineKeyboardMarkup | None:
    """Кнопка, открывающая WhatsApp с готовым текстом клиенту (номер — из заказа)."""
    phone = invoice.order.customer_phone
    url = wa_link(phone, client_message(invoice, shop, items=False))
    if not fits(url):
        return None
    number = normalize_phone(phone)
    label = f"📲 Отправить в WhatsApp · +{number}" if number else "📲 Отправить в WhatsApp (выбрать контакт)"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, url=url)]])


async def send_client_message(message: Message, invoice: Invoice):
    """Текст для клиента + кнопка WhatsApp. PDF флорист прикладывает в WhatsApp сам."""
    text = ("📨 <b>Текст для клиента</b>\n\n"
            f"<code>{escape(client_message(invoice, app.shop))}</code>\n\n"
            "Нажмите кнопку — WhatsApp откроет чат с клиентом и готовым текстом. "
            "Затем приложите PDF-счёт (📎 → Документ) и отправьте.")
    keyboard = whatsapp_keyboard(invoice, app.shop)
    try:
        await message.answer(text, reply_markup=keyboard)
    except TelegramBadRequest:  # Telegram не принял ссылку — отправляем текст без кнопки
        log.warning("Кнопка WhatsApp не принята Telegram, отправляю без неё", exc_info=True)
        await message.answer(text)


@router.callback_query(F.data == "confirm")
async def on_confirm(callback: CallbackQuery, bot: Bot):
    chat_id = callback.message.chat.id
    draft = drafts.get(chat_id)
    if draft is None:
        await callback.answer("Черновик уже обработан", show_alert=True)
        return
    if draft.invoice.has_unknown:
        await callback.answer("Сначала уточните позиции, которых нет в прайсе", show_alert=True)
        return
    if chat_id in finalizing:  # защита от двойного нажатия — иначе выйдет два счёта
        await callback.answer("Счёт уже формируется…")
        return
    finalizing.add(chat_id)
    invoice = draft.invoice
    try:
        pdf = await asyncio.to_thread(app.finalize, invoice, chat_id, draft.transcript, who(callback.from_user))
    except Exception:
        # Черновик не удаляем: флорист сможет нажать кнопку ещё раз
        log.exception("Не удалось выставить счёт")
        await callback.answer("😔 Не получилось сформировать счёт. Попробуйте ещё раз.", show_alert=True)
        return
    finally:
        finalizing.discard(chat_id)
    drafts.pop(chat_id, None)
    await callback.message.edit_reply_markup(reply_markup=None)

    await callback.message.answer_document(
        FSInputFile(pdf, filename=f"Счёт №{invoice.number}.pdf"),
        caption=f"✅ Счёт №{invoice.number} на {rub(invoice.total)} готов.",
    )
    await send_client_message(callback.message, invoice)
    await callback.message.answer(assembly_message(invoice))
    courier = courier_message(invoice)
    if courier:
        await callback.message.answer(courier)

    # Карточка заказа со статусом — здесь и в общем чате магазина
    order = await asyncio.to_thread(app.store.get, invoice.number)
    await callback.message.answer(await card_text(order), reply_markup=card_keyboard(order))
    await notify(bot, order, f"🆕 <b>Новый заказ</b> от {escape(who(callback.from_user) or 'флориста')}",
                 exclude_chat=chat_id, with_card=True)
    await callback.answer()


async def main():
    global app
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app = FlowerCheck()
    if not app.config.telegram_token:
        raise SystemExit("Укажите TELEGRAM_BOT_TOKEN в файле .env (токен выдаёт @BotFather)")
    log.info("Разбор заказов: %s", app.parser.name)
    if not app.config.manager_ids:
        log.warning("MANAGER_IDS не задан — права менеджера есть у всех (режим демо)")
    if app.config.shop_chat_id is None:
        log.info("SHOP_CHAT_ID не задан — общий чат магазина не используется")
    bot = Bot(app.config.telegram_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_routers(public, router, guest)
    dashboard = await start_dashboard(app.store, app.config)
    try:
        await dp.start_polling(bot)
    finally:
        if dashboard:
            await dashboard.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
