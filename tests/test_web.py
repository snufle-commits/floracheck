"""Тесты веб-панели: аналитика за период, API, пароль, выгрузка."""

import asyncio
import base64
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from flowercheck.catalog import Catalog
from flowercheck.demo import generate
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.storage import OrderStore
from flowercheck.web import _authorized, make_app, period_range

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(ROOT / "data" / "price_list.csv")


@pytest.fixture
def store(tmp_path, catalog):
    store = OrderStore(tmp_path / "orders.db")

    def add(text, days_ago=0, hour=12):
        invoice = build_invoice(RulesParser(catalog).parse(text, TODAY), catalog)
        invoice.created_at = datetime.combine(TODAY - timedelta(days=days_ago), datetime.min.time()).replace(hour=hour)
        return store.save(invoice, chat_id=1, created_by="Флорист")

    store.add = add
    return store


def test_period_range():
    assert period_range("today", TODAY) == (TODAY, TODAY)
    assert period_range("7", TODAY) == (TODAY - timedelta(days=6), TODAY)
    assert period_range("all", TODAY) == (None, TODAY)
    assert period_range("мусор", TODAY) == (TODAY - timedelta(days=29), TODAY)


def test_analytics(store):
    a = store.add("Для Анны семь пионов, доставка на Ленина 5 сегодня к 18:00", hour=10)
    store.add("Для Анны пять тюльпанов", days_ago=2, hour=15)
    c = store.add("три белые розы", hour=10)
    store.add("семь пионов", days_ago=10)  # прошлый период для «7 дней»
    store.set_status(c, "cancelled")
    store.set_paid(a, True)

    s = store.analytics(TODAY - timedelta(days=6), TODAY)
    k = s["kpi"]
    peony7, tulip5 = 7 * 350, 5 * 90
    assert k["orders"] == 2  # отменённый не считается
    assert k["revenue"] == peony7 + 400 + tulip5  # пионы + доставка + тюльпаны
    assert k["avg_check"] == round(k["revenue"] / 2)
    assert k["paid"] == peony7 + 400
    assert k["prev_orders"] == 1 and k["prev_revenue"] == peony7  # дни 7–13 назад
    assert k["delivery_share"] == 0.5
    assert len(s["by_day"]) == 7 and s["by_day"][-1]["revenue"] == peony7 + 400
    assert s["by_status"]["cancelled"] == 1 and s["by_status"]["new"] == 2
    assert s["by_hour"][10] == 1 and s["by_hour"][15] == 1
    names = [i["name"] for i in s["top_items"]]
    assert names[0] == "Пион" and "Доставка по городу" not in names  # услуги не в рейтинге
    assert s["top_customers"][0] == {**s["top_customers"][0], "name": "Анна", "orders": 2}

    month = store.analytics(TODAY - timedelta(days=29), TODAY)
    assert month["kpi"]["orders"] == 3


def test_analytics_empty(tmp_path):
    s = OrderStore(tmp_path / "empty.db").analytics(None, TODAY)
    assert s["kpi"]["orders"] == 0 and s["kpi"]["avg_check"] == 0 and len(s["by_day"]) == 1


def test_demo_data(tmp_path):
    path = tmp_path / "demo.db"
    count = generate(path, days=14)
    store = OrderStore(path)
    s = store.analytics(TODAY - timedelta(days=13), TODAY)
    assert count > 20 and s["kpi"]["orders"] + s["kpi"]["cancelled"] == count
    assert s["by_status"]["done"] > 0 and s["top_items"]


def test_password():
    header = "Basic " + base64.b64encode("любой:секрет".encode()).decode()
    assert _authorized(header, "секрет")
    assert not _authorized(header, "другой") and not _authorized("", "секрет")
    assert not _authorized("Basic !!!", "секрет")


async def _client(app):
    client = TestClient(TestServer(app))
    await client.start_server()
    return client


def test_api(store):
    oid = store.add("Для Анны семь пионов, доставка на Ленина 5 сегодня к 18:00, открытка: С любовью",
                    days_ago=1)  # оформлен вчера, статус меняется сейчас — история идёт по времени
    store.set_status(oid, "assembling", "Ольга")

    async def run():
        client = await _client(make_app(store))
        try:
            page = await client.get("/")
            assert page.status == 200 and "Флорачек" in await page.text()
            assert page.headers["Cache-Control"] == "no-store"

            stats = await (await client.get("/api/stats?period=7")).json()
            assert stats["kpi"]["orders"] == 1

            orders = await (await client.get("/api/orders?period=all")).json()
            assert orders[0]["id"] == oid and orders[0]["slot"].endswith("18:00")

            today = await (await client.get("/api/today")).json()
            assert [o["id"] for o in today] == [oid]

            one = await (await client.get(f"/api/orders/{oid}")).json()
            assert one["card_text"] == "С любовью" and one["status"] == "assembling"
            assert [h["by"] for h in one["history"]] == ["Флорист", "Ольга"]
            assert one["history"][-1]["value"] == "🌷 Собирается"

            assert (await client.get("/api/orders/999")).status == 404
            assert (await client.get("/api/orders/abc")).status == 404

            csv = await client.get("/export.csv")
            assert csv.status == 200 and "attachment" in csv.headers["Content-Disposition"]
            assert "Пион × 7" in (await csv.read()).decode("utf-8-sig")
        finally:
            await client.close()

    asyncio.run(run())


def test_api_requires_password(store):
    async def run():
        client = await _client(make_app(store, password="секрет"))
        try:
            assert (await client.get("/api/stats")).status == 401
            auth = {"Authorization": "Basic " + base64.b64encode("x:секрет".encode()).decode()}
            assert (await client.get("/api/stats", headers=auth)).status == 200
        finally:
            await client.close()

    asyncio.run(run())
