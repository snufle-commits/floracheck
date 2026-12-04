"""Оплата через Kaspi: QR магазина в счёте, валюта тенге, настройки shop.json."""

import json
from datetime import date
from pathlib import Path

import pytest

from flowercheck.catalog import Catalog
from flowercheck.invoice_pdf import CURRENCY, money, render_invoice, set_currency
from flowercheck.parsers.rules import RulesParser
from flowercheck.payment import kaspi_qr, payment_kind, qr_png
from flowercheck.pricing import build_invoice
from flowercheck.service import load_shop

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def tenge():
    old = CURRENCY["symbol"]
    set_currency("₸")
    yield
    set_currency(old)


@pytest.fixture
def invoice():
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
    inv = build_invoice(RulesParser(catalog).parse("семь пионов, крафт", date.today()), catalog)
    inv.number = 12
    return inv


@pytest.fixture
def qr_file(tmp_path):
    path = tmp_path / "kaspi_qr.png"
    path.write_bytes(qr_png("https://example.com/demo"))
    return path


def test_money_in_tenge():
    assert money(12500) == "12 500 ₸"
    set_currency("₽")
    assert money(500) == "500 ₽"


def test_payment_kind():
    assert payment_kind({"type": "kaspi"}) == "kaspi"
    assert payment_kind({"phone": "+7 700"}) == "kaspi"
    assert payment_kind({"bic": "1", "corr_account": "3"}) == "gost"  # старый shop.json


def test_kaspi_qr_sources(tmp_path, qr_file):
    png, ratio = kaspi_qr({"qr_image": "kaspi_qr.png"}, tmp_path)  # путь от папки shop.json
    assert png.startswith(b"\x89PNG") and ratio == 1.0
    png, _ = kaspi_qr({"pay_link": "https://pay.kaspi.kz/pay/demo"}, tmp_path)
    assert png.startswith(b"\x89PNG")
    assert kaspi_qr({"phone": "+7 700 000-00-00"}, tmp_path) is None


def test_kaspi_qr_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        kaspi_qr({"qr_image": "нет.png"}, tmp_path)
    (tmp_path / "text.png").write_text("не картинка")
    with pytest.raises(ValueError):
        kaspi_qr({"qr_image": "text.png"}, tmp_path)
    with pytest.raises(ValueError):
        kaspi_qr({"pay_link": "javascript:alert(1)"}, tmp_path)


def test_pdf_with_kaspi_qr(invoice, qr_file, tmp_path):
    shop = {"name": "Тест", "_base_dir": str(tmp_path),
            "payment": {"type": "kaspi", "qr_image": qr_file.name, "phone": "+7 700 000-00-00",
                        "recipient": "ИП <Тест>", "bin": "123456789012"}}
    data = render_invoice(invoice, shop, tmp_path / "s.pdf").read_bytes()
    assert data.startswith(b"%PDF") and b"/Subtype /Image" in data


def test_pdf_without_qr_uses_phone(invoice, tmp_path):
    shop = {"name": "Тест", "payment": {"type": "kaspi", "phone": "+7 700 000-00-00"}}
    data = render_invoice(invoice, shop, tmp_path / "s.pdf").read_bytes()
    assert data.startswith(b"%PDF") and b"/Subtype /Image" not in data


def test_load_shop(tmp_path):
    path = tmp_path / "shop.json"
    path.write_text(json.dumps({"name": "Тест", "currency": "$"}), encoding="utf-8")
    shop = load_shop(path)
    assert shop["_base_dir"] == str(tmp_path.resolve()) and money(5) == "5 $"


def test_project_shop_is_kaspi():
    shop = json.loads((ROOT / "data" / "shop.json").read_text(encoding="utf-8"))
    assert shop["currency"] == "₸" and payment_kind(shop["payment"]) == "kaspi"
