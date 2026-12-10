"""Тесты защитного слоя: SQL-инъекции, XSS, заголовки безопасности, проверка входных данных."""

import asyncio
from datetime import date
from pathlib import Path

import pytest

from conftest import PASSWORD, add_user, login_as, start
from flowercheck.catalog import Catalog
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.security import find_attack, safe_dumps
from flowercheck.storage import OrderStore
from flowercheck.users import UserStore, hash_password
from flowercheck.web import make_app

ROOT = Path(__file__).resolve().parent.parent

SQLI = [
    "' OR 1=1 --", "' OR '1'='1", "admin'--", "1 OR 1=1", "1; DROP TABLE orders", "' UNION SELECT password_hash FROM users--",
    "1' AND sleep(5)#", "x'; ATTACH DATABASE '/tmp/x.db' AS x;--", "1 /**/UNION/**/SELECT 1",
    "%27%20OR%201%3D1--", "SELECT name FROM sqlite_master", "') OR ('a'='a",
]
XSS = [
    "<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<svg/onload=alert(1)>", "javascript:alert(1)",
    "%3Cscript%3Ealert(1)%3C/script%3E", "%253Cscript%253E", "&lt;script&gt;alert(1)", "＜script＞alert(1)",
    '" onmouseover="alert(1)', "<iframe src=//evil>", "data:text/html,<b>x</b>", "\\u003cscript",
]
BENIGN = [
    "Айгерим Сапарова", "O'Neil", "Анна-Мария", "ул. Абая 10, кв. 5", "Для мамы — 7 пионов", "today", "30",
    "+7 701 123-45-67", "Rozy2026", "select", "Скидка 10% для постоянных", "Иван & Мария", "2 < 3 и 5 > 4",
]


@pytest.mark.parametrize("value", SQLI)
def test_detects_sql_injection(value):
    assert find_attack(value) == "sql"


@pytest.mark.parametrize("value", XSS)
def test_detects_xss(value):
    assert find_attack(value) == "xss"


@pytest.mark.parametrize("value", BENIGN)
def test_benign_text_passes(value):
    assert find_attack(value) is None


def test_control_characters():
    assert find_attack("anna\x00admin") == "control" and find_attack("a%00b") == "control"


def test_sql_is_parameterized(db_target):
    """Даже если вредная строка дойдёт до базы, она останется просто текстом."""
    store = UserStore(db_target("users"))
    evil = "x'); DROP TABLE users; --"
    store.create("anna", evil, hash_password(PASSWORD), "florist", "active")
    assert store.by_username("anna' OR '1'='1") is None
    assert store.by_username("' OR 1=1 --") is None
    assert store.all()[0].full_name == evil and store.count() == 1  # таблица цела, строка сохранена как есть
    with pytest.raises(ValueError):
        store.update(1, password_hash="x")  # колонки вне белого списка не меняются
    orders = OrderStore(db_target("orders"))
    with pytest.raises(ValueError):
        orders._update(1, "status = 'done' --", "x", "x", None)


def test_safe_dumps_escapes_html():
    text = safe_dumps({"name": "</script><img src=x onerror=alert(1)>", "amp": "A&B", "ls": "\u2028"})
    assert "<" not in text and ">" not in text and "&" not in text and "\u2028" not in text
    assert "\\u003c/script\\u003e" in text


@pytest.fixture
def client_app(db_target, auth):
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
    store = OrderStore(db_target("orders"))
    invoice = build_invoice(RulesParser(catalog).parse("семь пионов", date.today()), catalog)
    invoice.order.customer_name = '<img src=x onerror="alert(document.cookie)">'
    store.save(invoice, chat_id=1)
    add_user(auth, "manager", "manager")
    return make_app(store, auth)


def run(coro_fn, app):
    async def main():
        client = await start(app)
        try:
            await coro_fn(client)
        finally:
            await client.close()
    asyncio.run(main())


def test_stored_xss_is_escaped_in_api(client_app):
    """Имя клиента из голосового заказа со вставкой HTML уходит в браузер экранированным."""
    async def check(client):
        await login_as(client, "manager")
        r = await client.get("/api/orders?period=all")
        raw = await r.text()
        assert r.headers["Content-Type"].startswith("application/json")
        assert "<img" not in raw and "\\u003cimg" in raw
        assert (await r.json())[0]["customer"].startswith("<img")  # данные целы, просто закодированы

    run(check, client_app)


def test_security_headers_everywhere(client_app):
    async def check(client):
        for path, status in (("/login", 200), ("/static/auth.js", 200), ("/api/stats", 401), ("/api/missing", 404)):
            r = await client.get(path)
            assert r.status == status, path
            csp = r.headers["Content-Security-Policy"]
            assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp
            assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
            assert r.headers["Referrer-Policy"] == "no-referrer"
        r = await client.get("/api/missing")
        assert (await r.json())["code"] == "http_404"  # ошибки API — JSON без трассировок

    run(check, client_app)


def test_pages_have_no_inline_scripts():
    """CSP запрещает inline-скрипты — на страницах их и нет."""
    for page in (ROOT / "flowercheck" / "static").glob("*.html"):
        html = page.read_text(encoding="utf-8")
        assert "<script>" not in html and "onclick=" not in html and "javascript:" not in html, page.name


def test_input_guard(client_app):
    async def check(client):
        async def status(method, path, **kw):
            r = await client.request(method, path, **kw)
            return r.status, (await r.json()).get("code")

        assert await status("GET", "/api/orders?period=' OR 1=1--") == (400, "bad_input")
        assert await status("GET", "/api/orders?period=<script>alert(1)</script>") == (400, "bad_input")
        assert await status("GET", "/api/orders?period=%2527%2520OR%25201%253D1--") == (400, "bad_input")
        assert await status("GET", "/api/orders?period=a%00b") == (400, "bad_input")
        assert await status("GET", "/api/orders?period=" + "x" * 600) == (400, "bad_input")
        assert await status("GET", "/api/orders?" + "&".join(f"p{i}=1" for i in range(25))) == (400, "bad_input")

        login = "/api/auth/login"
        assert await status("POST", login, data="username=a&password=b",
                            headers={"Content-Type": "application/x-www-form-urlencoded"}) == (415, "unsupported_media_type")
        assert await status("POST", login, data="{не json", headers={"Content-Type": "application/json"}) == (400, "bad_json")
        assert await status("POST", login, data='{"username": NaN}', headers={"Content-Type": "application/json"}) == (400, "bad_json")
        assert await status("POST", login, json={"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}) == (400, "bad_input")
        assert await status("POST", login, json={"username": "admin' OR '1'='1", "password": "x"}) == (400, "bad_input")
        assert await status("POST", login, data=b'{"username": "\xff"}', headers={"Content-Type": "application/json"}) == (400, "bad_json")
        assert await status("POST", login, json={"username": "x" * 20000}) == (413, "too_large")
        assert await status("POST", "/api/auth/register", json={
            "full_name": "<script>alert(1)</script>", "username": "evil", "password": PASSWORD, "role": "florist"}) == (400, "bad_input")

    run(check, client_app)


def test_password_may_contain_anything(client_app):
    """Пароль не фильтруется: в SQL он не попадает (хранится только хэш) и никуда не выводится."""
    async def check(client):
        password = "' OR 1=1 --<script>9"
        r = await client.post("/api/auth/register", json={
            "full_name": "Анна Ким", "username": "anna", "password": password, "role": "florist"})
        assert r.status == 201
        r = await client.post("/api/auth/login", json={"username": "anna", "password": password})
        assert r.status == 403 and (await r.json())["code"] == "pending"  # пароль верный, ждёт подтверждения

    run(check, client_app)
