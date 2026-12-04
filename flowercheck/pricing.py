"""Расчёт счёта. Цены всегда берутся из прайса — языковая модель их не придумывает."""

from .catalog import Catalog
from .models import Invoice, InvoiceLine, ParsedOrder


def build_invoice(order: ParsedOrder, catalog: Catalog) -> Invoice:
    lines: list[InvoiceLine] = []
    by_sku: dict[str, InvoiceLine] = {}

    for item in order.items:
        if item.quantity <= 0:
            continue
        product = catalog.get(item.sku)
        if product is None:
            product, _ = catalog.match(item.spoken_name)
        if product is None:
            lines.append(InvoiceLine(None, item.spoken_name, "шт", item.quantity, 0, known=False))
            continue
        if product.sku in by_sku:  # одинаковые позиции складываем
            by_sku[product.sku].quantity += item.quantity
            continue
        line = InvoiceLine(product.sku, product.name, product.unit, item.quantity, product.price)
        by_sku[product.sku] = line
        lines.append(line)

    categories = {catalog.get(sku).category for sku in by_sku}

    # Есть текст открытки, а самой открытки в заказе нет — добавляем
    if order.card_text and "card" not in categories:
        card = catalog.first_in_category("card")
        if card:
            lines.append(InvoiceLine(card.sku, card.name, card.unit, 1, card.price))

    # Указан адрес — значит, нужна доставка
    if order.delivery_address and "delivery" not in categories:
        delivery = catalog.first_in_category("delivery")
        if delivery:
            lines.append(InvoiceLine(delivery.sku, delivery.name, delivery.unit, 1, delivery.price))

    return Invoice(order=order, lines=lines)
