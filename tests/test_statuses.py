"""Тесты статусов заказов: жизненный цикл, история, списки, отчёт, выгрузка, роли, миграция базы."""

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from flowercheck.catalog import Catalog
from flowercheck.config import Config, _ids
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.storage import OrderStore, next_status, prev_status
from flowercheck.texts import order_card, orders_list, report_message

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(ROOT / "data" / "price_list.csv")


@pytest.fixture
def store(tmp_path):
    return OrderStore(tmp_path / "orders.db")


def make(store, catalog, text, when=None):
    invoice = build_invoice(RulesParser(catalog).parse(text, TODAY), catalog)
    if when:
        invoice.created_at = when
    return store.save(invoice, chat_id=1, created_by="Флорист")


def test_lifecycle_with_delivery(store, catalog):
    oid = make(store, catalog, "Для Анны семь пионов, доставка на Ленина 5 завтра к шести")
    order = store.get(oid)
    assert order["status"] == "new" and not order["paid"]
    path = []
    while (nxt := next_status(order)) is not None:
        order = store.set_status(oid, nxt, "Ольга")
        path.append(order["status"])
    assert path == ["assembling", "ready", "courier", "done"]
    assert [h["value"] for h in store.history(oid) if h["field"] == "status"] == \
        ["new", "assembling", "ready", "courier", "done"]
    assert store.history(oid)[-1]["changed_by"] == "Ольга"


def test_pickup_skips_courier(store, catalog):
    oid = make(store, catalog, "пятнадцать красных роз, крафт")  # без адреса — самовывоз
    order = store.set_status(oid, "ready")
    assert next_status(order) == "done"
    order = store.set_status(oid, "done")
    assert prev_status(order) == "ready"


def test_back_and_cancel(store, catalog):
    oid = make(store, catalog, "семь пионов")
    order = store.get(oid)
    assert prev_status(order) is None
    order = store.set_status(oid, "cancelled")
    assert next_status(order) is None and prev_status(order) == "new"
    with pytest.raises(ValueError):
        store.set_status(oid, "lost")
    with pytest.raises(KeyError):
        store.set_status(999, "ready")


def test_paid_and_lists(store, catalog):
    a = make(store, catalog, "семь пионов")
    b = make(store, catalog, "двадцать пять тюльпанов")
    store.set_paid(a, True, "Менеджер")
    store.set_status(b, "assembling")
    assert [o["id"] for o in store.list_orders(unpaid=True)] == [b]
    assert [o["id"] for o in store.list_orders(statuses=("assembling",))] == [b]
    assert store.history(a)[-1] == {**store.history(a)[-1], "field": "paid", "value": "1"}


def test_today_sorted_by_delivery_time(store, catalog):
    late = make(store, catalog, "семь пионов, доставка на Ленина 5 сегодня к 19:30")
    early = make(store, catalog, "три розы, доставка на Мира 1 сегодня к 10:00")
    pickup = make(store, catalog, "пять тюльпанов")  # без даты, оформлен сегодня
    make(store, catalog, "семь пионов, доставка на Садовую 2 послезавтра к шести")  # не сегодня
    cancelled = make(store, catalog, "семь пионов, доставка на Ленина 5 сегодня к 9:00")
    store.set_status(cancelled, "cancelled")
    assert [o["id"] for o in store.for_day(TODAY)] == [early, late, pickup]


def test_report_and_export(store, catalog, tmp_path):
    a = make(store, catalog, "семь пионов")
    make(store, catalog, "пять тюльпанов", when=datetime.now() - timedelta(days=3))
    c = make(store, catalog, "три розы")
    store.set_status(c, "cancelled")
    rep = store.report(TODAY)
    assert rep["day"][0] == 1  # отменённый не считается
    assert rep["week"][0] == 2
    assert rep["by_status"] == {"new": 2, "cancelled": 1}
    assert "Сегодня: 1" in report_message(rep)

    path = store.export_csv(tmp_path / "orders.csv")
    text = path.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].startswith("№;Создан;Клиент")
    assert len(text.splitlines()) == 4 and "Пион × 7" in text and str(a) in text


def test_card_and_list_text(store, catalog):
    oid = make(store, catalog, "Для Анны семь пионов, доставка на Ленина 5 сегодня к 18:00, "
                               "открытка: С днём рождения")
    order = store.set_status(oid, "assembling", "Ольга")
    card = order_card(order, store.history(oid)[-1])
    assert f"Заказ №{oid}" in card and "🌷 Собирается" in card and "❗ не оплачен" in card
    assert "Пион — 7 шт" in card and "Ленина 5" in card and "Ольга" in card
    assert "Доставка по городу" not in card  # услуга доставки не строка сборки
    assert "18:00 · <b>№" in orders_list("Сегодня", [order])


def test_migration_of_old_database(tmp_path):
    """База, созданная до появления статусов, открывается и получает новые колонки."""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, "
                 "chat_id INTEGER, customer TEXT, total INTEGER NOT NULL, transcript TEXT, "
                 "order_json TEXT NOT NULL, lines_json TEXT NOT NULL)")
    conn.execute("INSERT INTO orders (created_at, chat_id, customer, total, transcript, order_json, lines_json) "
                 "VALUES ('2026-12-01T10:00:00', 1, 'Анна', 550, '', '{\"items\": []}', "
                 "'[{\"sku\": \"peony\", \"name\": \"Пион\", \"quantity\": 1, \"price\": 350, \"amount\": 350}]')")
    conn.commit()
    conn.close()

    store = OrderStore(path)
    order = store.get(1)
    assert order["status"] == "new" and order["paid"] is False
    assert "Пион — 1 шт" in order_card(order)  # у старых строк нет единицы — берём «шт»
    assert store.set_status(1, "ready")["status"] == "ready"


def test_roles():
    assert _ids(" 1, 2,3 ") == {1, 2, 3} and _ids(None) == frozenset()
    base = dict(telegram_token=None, anthropic_key=None, parser="rules", claude_model="", whisper_model="",
                whisper_device="cpu", price_list=Path(), shop_file=Path(), db_path=Path(), out_dir=Path())
    demo = Config(**base)
    assert demo.is_manager(5) and demo.is_staff(5)  # без настроек — режим демо
    shop = Config(**base, manager_ids=frozenset({1}), staff_ids=frozenset({2}))
    assert shop.is_manager(1) and not shop.is_manager(2)
    assert shop.is_staff(1) and shop.is_staff(2) and not shop.is_staff(3)


def test_card_buttons():
    from flowercheck.bot import card_keyboard

    order = {"id": 7, "status": "ready", "paid": False, "order": {"delivery_address": "Ленина 5"}}
    data = [b.callback_data for row in card_keyboard(order).inline_keyboard for b in row]
    assert data == ["st:7:courier", "st:7:assembling", "pay:7:1", "ref:7", "st:7:cancelled"]
    done = {**order, "status": "done", "paid": True}
    data = [b.callback_data for row in card_keyboard(done).inline_keyboard for b in row]
    assert "st:7:cancelled" not in data and "pay:7:0" in data
