"""Тексты сообщений бота: черновик заказа, карточка курьера, сборочный лист."""

from datetime import date
from html import escape

from .invoice_pdf import qty, rub
from .models import Invoice
from .payment import payment_kind
from .storage import STATUSES, delivery_slot


def draft_message(invoice: Invoice, transcript: str | None = None) -> str:
    o = invoice.order
    parts = []
    if transcript:
        parts.append(f"🎙 <i>{escape(transcript)}</i>\n")
    parts.append("<b>Черновик заказа</b>")
    if o.customer_name or o.customer_phone:
        parts.append(f"👤 {escape(o.customer_name or '')} {escape(o.customer_phone or '')}".rstrip())
    parts.append("")
    for line in invoice.lines:
        if line.known:
            parts.append(f"• {escape(line.name)} — {qty(line.quantity, line.unit)} × {line.price} = <b>{rub(line.amount)}</b>")
        else:
            parts.append(f"• ⚠️ {escape(line.name)} — {line.quantity} шт, <b>нет в прайсе</b>")
    parts.append(f"\n💰 <b>Итого: {rub(invoice.total)}</b>")
    if o.delivery_address or o.delivery_time:
        parts.append(f"🚚 {escape(o.delivery_address or 'самовывоз')}"
                     + (f", {escape(o.delivery_time)}" if o.delivery_time else ""))
    if o.card_text:
        parts.append(f"💌 «{escape(o.card_text)}»")
    if o.comment:
        parts.append(f"📝 {escape(o.comment)}")
    if invoice.has_unknown:
        parts.append("\n⚠️ Некоторых позиций нет в прайсе — назовите замену или уберите их.")
    parts.append("\nВсё верно? Если нет — скажите или напишите правку, "
                 "например: «не пятнадцать, а семнадцать роз».")
    return "\n".join(parts)


def payment_hint(invoice: Invoice, shop: dict) -> str:
    """Как оплатить — строка для клиента (Kaspi или QR банка)."""
    payment = shop.get("payment") or {}
    if payment_kind(payment) != "kaspi":
        return "Оплатить можно по QR-коду в счёте."
    ways = []
    if payment.get("qr_image") or payment.get("pay_link"):
        ways.append("отсканируйте Kaspi QR в счёте")
    if payment.get("phone"):
        ways.append(f"переведите на Kaspi по номеру {payment['phone']}")
    how = " или ".join(ways) or "через Kaspi"
    return f"Оплата через Kaspi: {how}. В комментарии укажите «Заказ №{invoice.number}»."


def client_message(invoice: Invoice, shop: dict | str, items: bool = True) -> str:
    """Сообщение клиенту. items=False — короткий вариант для WhatsApp (состав есть в PDF)."""
    shop = {"name": shop} if isinstance(shop, str) else shop
    o = invoice.order
    hello = f"Здравствуйте, {o.customer_name}!" if o.customer_name else "Здравствуйте!"
    lines = [hello, f"Ваш заказ №{invoice.number} в «{shop['name']}»" + (":" if items else ".")]
    if items:
        for line in invoice.lines:
            lines.append(f"— {line.name}: {qty(line.quantity, line.unit)}")
    lines.append(f"Сумма к оплате: {rub(invoice.total)}.")
    if o.delivery_address:
        lines.append(f"Доставка: {o.delivery_address}" + (f", {o.delivery_time}" if o.delivery_time else "") + ".")
    if shop.get("payment"):
        lines.append(payment_hint(invoice, shop))
    lines.append("Счёт в PDF прикладываю. Спасибо!")
    return "\n".join(lines)


def assembly_message(invoice: Invoice) -> str:
    lines = [f"🌷 <b>Сборка заказа №{invoice.number}</b>"]
    for line in invoice.lines:
        if line.sku and line.sku.startswith("delivery"):
            continue
        lines.append(f"☐ {escape(line.name)} — {qty(line.quantity, line.unit)}")
    if invoice.order.comment:
        lines.append(f"📝 {escape(invoice.order.comment)}")
    if invoice.order.card_text:
        lines.append(f"💌 Открытка: «{escape(invoice.order.card_text)}»")
    return "\n".join(lines)


# --- заказы со статусами (карточка, списки, отчёт) ------------------------------------

def _paid_mark(order: dict) -> str:
    return "💰 оплачен" if order["paid"] else "❗ не оплачен"


def order_card(order: dict, last_change: dict | None = None) -> str:
    """Карточка заказа для флористов и менеджера: статус, оплата, состав, доставка."""
    o = order["order"]
    lines = [f"<b>Заказ №{order['id']}</b> · {rub(order['total'])}",
             f"{STATUSES[order['status']]} · {_paid_mark(order)}"]
    who = " ".join(x for x in (o.get("customer_name"), o.get("customer_phone")) if x)
    if who:
        lines.append(f"👤 {escape(who)}")
    if o.get("delivery_address") or o.get("delivery_time"):
        lines.append(f"🚚 {escape(o.get('delivery_address') or 'самовывоз')}"
                     + (f", {escape(o['delivery_time'])}" if o.get("delivery_time") else ""))
    lines.append("")
    for l in order["lines"]:
        if l.get("sku") == "delivery":
            continue
        lines.append(f"• {escape(l['name'])} — {qty(l['quantity'], l.get('unit', 'шт'))}")
    if o.get("card_text"):
        lines.append(f"💌 «{escape(o['card_text'])}»")
    if o.get("comment"):
        lines.append(f"📝 {escape(o['comment'])}")
    if last_change:
        by = f"{escape(last_change['changed_by'])}, " if last_change.get("changed_by") else ""
        lines.append(f"\n<i>Изменено: {by}{last_change['changed_at']:%d.%m %H:%M}</i>")
    return "\n".join(lines)


def order_line(order: dict) -> str:
    """Одна строка списка: время доставки, номер, клиент, статус, сумма, оплата."""
    ddmm, hhmm = delivery_slot(order)
    if ddmm and ddmm != f"{date.today():%d.%m}":  # не сегодня — показываем и дату
        when = f"{ddmm} {hhmm}" if hhmm else ddmm
    else:
        when = hhmm or f"{order['created_at']:%d.%m}"
    pay = "💰" if order["paid"] else "❗"
    return (f"{when} · <b>№{order['id']}</b> · {escape(order['customer'] or '—')} · "
            f"{STATUSES[order['status']]} · {rub(order['total'])} {pay}")


def orders_list(title: str, orders: list[dict]) -> str:
    if not orders:
        return f"<b>{title}</b>\n\nЗаказов нет."
    return f"<b>{title}</b>\n\n" + "\n".join(order_line(o) for o in orders) + \
        "\n\n<i>Нажмите номер заказа, чтобы открыть карточку.</i>"


def report_message(rep: dict) -> str:
    (d_count, d_sum), (w_count, w_sum) = rep["day"], rep["week"]
    u_count, u_sum = rep["unpaid"]
    lines = ["<b>📊 Отчёт</b>",
             f"Сегодня: {d_count} заказ(ов) на {rub(d_sum)}",
             f"За 7 дней: {w_count} заказ(ов) на {rub(w_sum)}",
             f"Не оплачено: {u_count} на {rub(u_sum)}",
             "", "<b>Статусы за 7 дней</b>"]
    for key, label in STATUSES.items():
        if rep["by_status"].get(key):
            lines.append(f"{label}: {rep['by_status'][key]}")
    return "\n".join(lines)


def courier_message(invoice: Invoice) -> str | None:
    o = invoice.order
    if not o.delivery_address:
        return None
    lines = [f"🚚 <b>Доставка, заказ №{invoice.number}</b>",
             f"📍 {escape(o.delivery_address)}"]
    if o.delivery_time:
        lines.append(f"🕕 {escape(o.delivery_time)}")
    recipient = " ".join(x for x in (o.recipient_name, o.recipient_phone) if x)
    customer = " ".join(x for x in (o.customer_name, o.customer_phone) if x)
    if recipient:
        lines.append(f"🎁 Получатель: {escape(recipient)}")
    if customer:
        lines.append(f"👤 Заказчик: {escape(customer)}")
    if o.card_text:
        lines.append(f"💌 Открытка вложена: «{escape(o.card_text)}»")
    return "\n".join(lines)
