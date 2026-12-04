"""Кнопка «Отправить в WhatsApp»: номер клиента, ссылка wa.me, текст с оплатой через Kaspi."""

from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from flowercheck.catalog import Catalog
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.texts import client_message
from flowercheck.whatsapp import normalize_phone, wa_link

ROOT = Path(__file__).resolve().parent.parent
SHOP = {"name": "Пион", "payment": {"type": "kaspi", "qr_image": "kaspi_qr.png", "phone": "+7 700 000-00-00"}}


@pytest.fixture
def invoice():
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
    inv = build_invoice(RulesParser(catalog).parse(
        "Счёт для Анны, телефон 8 701 123 45 67: семь пионов, крафт, доставка на Абая 10 завтра к шести",
        date.today()), catalog)
    inv.number = 42
    return inv


@pytest.mark.parametrize("raw, expected", [
    ("+7 701 123-45-67", "77011234567"),
    ("8 (701) 123 45 67", "77011234567"),
    ("701 123 45 67", "77011234567"),
    ("+998 90 123 45 67", "998901234567"),  # Узбекистан — номер с «+» сохраняется
    ("123", None),
    ("", None),
    (None, None),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_wa_link():
    url = wa_link("8 701 123 45 67", "Заказ №1 & оплата")
    parsed = urlparse(url)
    assert parsed.netloc == "wa.me" and parsed.path == "/77011234567"
    assert parse_qs(parsed.query)["text"] == ["Заказ №1 & оплата"]
    assert wa_link(None, "текст").startswith("https://wa.me/?text=")  # без номера — выбор контакта


def test_client_message_kaspi(invoice):
    text = client_message(invoice, SHOP)
    assert "Здравствуйте, Анна!" in text and "№42" in text and "Пион — " not in text
    assert "отсканируйте Kaspi QR в счёте или переведите на Kaspi по номеру +7 700 000-00-00" in text
    assert "«Заказ №42»" in text
    short = client_message(invoice, SHOP, items=False)
    assert "— Пион" in text and "— Пион" not in short and "Сумма к оплате" in short
    assert "Ваш заказ №42 в «Пион»:" in client_message(invoice, "Пион")  # старый вызов по имени


def test_whatsapp_button(invoice):
    from flowercheck.bot import whatsapp_keyboard

    button = whatsapp_keyboard(invoice, SHOP).inline_keyboard[0][0]
    assert button.text.endswith("+77011234567") and button.url.startswith("https://wa.me/77011234567?text=")
    assert "Kaspi" in parse_qs(urlparse(button.url).query)["text"][0]

    invoice.order.customer_phone = None
    button = whatsapp_keyboard(invoice, SHOP).inline_keyboard[0][0]
    assert "выбрать контакт" in button.text and button.url.startswith("https://wa.me/?text=")

    invoice.order.delivery_address = "очень длинный адрес " * 100  # ссылка не влезет в кнопку
    assert whatsapp_keyboard(invoice, SHOP) is None


def test_dashboard_whatsapp_link():
    from flowercheck.web import order_json
    from datetime import datetime

    order = {"id": 5, "created_at": datetime.now(), "customer": "Анна", "total": 100, "status": "new",
             "paid": False, "order": {"customer_phone": "+7 701 123 45 67"}, "lines": []}
    assert order_json(order)["whatsapp"].startswith("https://wa.me/77011234567?text=")
    order["order"]["customer_phone"] = None
    assert order_json(order)["whatsapp"] == ""
