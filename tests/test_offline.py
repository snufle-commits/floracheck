"""Тесты офлайн-части: разбор заказа правилами, расчёт счёта, PDF.

Запуск:  python -m pytest -q
"""

from datetime import date
from pathlib import Path

import pytest

from flowercheck.catalog import Catalog
from flowercheck.invoice_pdf import qty, render_invoice
from flowercheck.parsers.rules import RulesParser, extract_numbers
from flowercheck.payment import payment_payload
from flowercheck.pricing import build_invoice

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 2)


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(ROOT / "data" / "price_list.csv")


@pytest.fixture(scope="module")
def parser(catalog):
    return RulesParser(catalog)


def quantities(order):
    return {i.sku: i.quantity for i in order.items}


@pytest.mark.parametrize("text, expected", [
    ("пятнадцать роз", [15]),
    ("сто одна роза", [101]),
    ("двадцать пять тюльпанов и 3 пиона", [25, 3]),
    ("не пятнадцать а семнадцать", [15, 17]),
])
def test_numbers(text, expected):
    assert extract_numbers(text)[0] == expected


def test_full_order(parser, catalog):
    text = ("Счёт для Анны: пятнадцать красных роз, три эвкалипта, крафт, лента. "
            "Доставка на Ленина 5, квартира 12, завтра к шести вечера. Открытка: «С днём рождения, мама»")
    order = parser.parse(text, TODAY)
    assert order.customer_name == "Анна"
    assert order.delivery_address == "Ленина 5, квартира 12"
    assert order.delivery_time == "03.12, 18:00"
    assert order.card_text == "С днём рождения, мама"
    assert quantities(order) == {"rose_red": 15, "eucalyptus": 3, "wrap_kraft": 1, "ribbon": 1, "card": 1}

    invoice = build_invoice(order, catalog)
    # 15×500 + 3×120 + 150 + 50 + открытка 100 + доставка 400
    assert invoice.total == 8560


def test_packaging_split_and_phone(parser):
    order = parser.parse("Для Ивана двадцать пять тюльпанов и пять веток гипсофилы в коробку, "
                         "телефон 8 912 345 67 89", TODAY)
    assert order.customer_name == "Иван"
    assert order.customer_phone == "89123456789"
    assert quantities(order) == {"tulip": 25, "gypsophila": 5, "hatbox": 1}


def test_unknown_item_is_flagged(parser, catalog):
    invoice = build_invoice(parser.parse("11 кустовых роз, 3 ранункулюса", TODAY), catalog)
    assert invoice.has_unknown
    assert [l.known for l in invoice.lines] == [True, False]


def test_corrections(parser):
    order = parser.parse("пятнадцать красных роз, крафт, лента", TODAY)
    order = parser.apply_correction(order, "не пятнадцать а семнадцать роз", TODAY)
    order = parser.apply_correction(order, "убери ленту и добавь две гипсофилы", TODAY)
    assert quantities(order) == {"rose_red": 17, "wrap_kraft": 1, "gypsophila": 2}


def test_delivery_added_automatically(parser, catalog):
    invoice = build_invoice(parser.parse("семь пионов, доставка по адресу Пушкина 10 к 19:30", TODAY), catalog)
    assert invoice.order.delivery_time == "02.12, 19:30"
    assert "delivery" in [l.sku for l in invoice.lines]


def test_payment_payload():
    payment = {"recipient": "ИП Тест", "account": "1", "bank_name": "Банк", "bic": "2", "corr_account": "3"}
    payload = payment_payload(payment, 3310, "Оплата заказа №1")
    assert payload.startswith("ST00012|")
    assert "Sum=331000" in payload


def test_plural_units():
    assert qty(1, "ветка") == "1 ветка"
    assert qty(3, "ветка") == "3 ветки"
    assert qty(12, "ветка") == "12 веток"
    assert qty(5, "шт") == "5 шт"


def test_pdf_renders(parser, catalog, tmp_path):
    invoice = build_invoice(parser.parse("пятнадцать красных роз, крафт", TODAY), catalog)
    invoice.number = 7
    shop = {"name": "Тестовый магазин", "payment": {
        "recipient": "ИП Тест", "account": "1", "bank_name": "Банк", "bic": "2", "corr_account": "3"}}
    path = render_invoice(invoice, shop, tmp_path / "s.pdf")
    assert path.read_bytes().startswith(b"%PDF")
