"""Доска заказов на сайте (смена статусов и оплаты, права ролей, конфликты) и ИИ-анализ продаж."""

import asyncio
from datetime import date
from pathlib import Path

import pytest

from conftest import add_user, login_as, start
from flowercheck.ai import AIUnavailable, summary
from flowercheck.catalog import Catalog
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.storage import OrderStore, StatusConflict
from flowercheck.web import make_app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def store(db_target):
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
    store = OrderStore(db_target("orders"))
    for text in ("Для Анны семь пионов, доставка на Ленина 5", "три белые розы"):
        store.save(build_invoice(RulesParser(catalog).parse(text, date.today()), catalog), chat_id=1)
    return store


class FakeNotifier:
    def __init__(self):
        self.sent = []

    async def send(self, order, text):
        self.sent.append((order["id"], text))


class FakeAnalyst:
    def __init__(self, fail=False):
        self.fail, self.prompts = fail, []

    async def status(self):
        return {"ready": True, "model": "qwen-test"}

    async def analyze(self, text):
        self.prompts.append(text)
        if self.fail:
            raise AIUnavailable("Ollama не запущена")
        for piece in ("## Главное\n", "Выручка **растёт**.\n", "- совет"):
            yield piece


def run(check, app):
    async def main():
        client = await start(app)
        try:
            await check(client)
        finally:
            await client.close()
    asyncio.run(main())


def test_store_status_conflict(store):
    store.set_status(1, "assembling", expected="new")
    with pytest.raises(StatusConflict) as e:
        store.set_status(1, "ready", expected="new")  # кто-то уже передвинул заказ
    assert e.value.order["status"] == "assembling"
    with pytest.raises(KeyError):
        store.set_status(999, "ready", expected="new")
    assert {o["id"] for o in store.board(7)} == {1, 2}


def test_board_status_and_paid(store, auth):
    add_user(auth, "olga", "florist")
    add_user(auth, "boss", "manager")
    notifier = FakeNotifier()

    async def check(client):
        csrf = await login_as(client, "olga")
        board = await (await client.get("/api/board?days=7")).json()
        assert [o["status"] for o in board] == ["new", "new"]

        r = await client.post("/api/orders/1/status", json={"status": "assembling", "expected": "new"}, headers=csrf)
        body = await r.json()
        assert r.status == 200 and body["status"] == "assembling" and body["history"][-1]["by"] == "Olga (сайт)"

        r = await client.post("/api/orders/1/status", json={"status": "ready", "expected": "new"}, headers=csrf)
        assert r.status == 409 and (await r.json())["order"]["status"] == "assembling"

        r = await client.post("/api/orders/2/status", json={"status": "cancelled", "expected": "new"}, headers=csrf)
        assert r.status == 403  # отменяет только менеджер
        assert (await client.post("/api/orders/2/status", json={"status": "boom", "expected": "new"},
                                  headers=csrf)).status == 422
        assert (await client.post("/api/orders/2/status", json={"status": "ready", "expected": "new"})).status == 403

        r = await client.post("/api/orders/2/paid", json={"paid": True}, headers=csrf)
        assert r.status == 200 and (await r.json())["paid"] is True

        csrf = await login_as(client, "boss")
        r = await client.post("/api/orders/2/status", json={"status": "cancelled", "expected": "new"}, headers=csrf)
        assert r.status == 200
        await asyncio.sleep(0.05)  # уведомления уходят в фоне

    run(check, make_app(store, auth, notifier=notifier))
    assert [oid for oid, _ in notifier.sent] == [1, 2, 2]
    assert "Собирается" in notifier.sent[0][1] and "сайт" in notifier.sent[0][1]


def test_ai_analysis(store, auth):
    add_user(auth, "olga", "florist")
    add_user(auth, "boss", "manager")
    analyst = FakeAnalyst()

    async def check(client):
        csrf = await login_as(client, "olga")
        assert (await client.post("/api/ai/analyze", json={"period": "7"}, headers=csrf)).status == 403

        csrf = await login_as(client, "boss")
        assert (await (await client.get("/api/ai/status")).json())["ready"] is True
        r = await client.post("/api/ai/analyze", json={"period": "7"}, headers=csrf)
        assert r.status == 200 and r.headers["Content-Type"].startswith("text/plain")
        assert "Content-Security-Policy" in r.headers
        assert await r.text() == "## Главное\nВыручка **растёт**.\n- совет"
        assert (await client.post("/api/ai/analyze", json={"period": "год"}, headers=csrf)).status == 422

    run(check, make_app(store, auth, analyst=analyst))
    assert "Выручка:" in analyst.prompts[0] and "Пион" in analyst.prompts[0]


def test_ai_unavailable(store, auth):
    add_user(auth, "boss", "manager")

    async def check(client):
        csrf = await login_as(client, "boss")
        r = await client.post("/api/ai/analyze", json={"period": "7"}, headers=csrf)
        assert r.status == 503 and "Ollama" in (await r.json())["error"]

    run(check, make_app(store, auth, analyst=FakeAnalyst(fail=True)))


def test_summary_uses_computed_numbers(store):
    text = summary(store.analytics(None, date.today()), "₸", "всё время")
    assert "Заказов: 2" in text and "₸" in text and "Топ позиций" in text
