"""Общие заготовки тестов: база (SQLite или PostgreSQL), быстрый scrypt, авторизация, вход сотрудника.

По умолчанию тесты пишут во временные файлы SQLite. Чтобы прогнать их на PostgreSQL:
    $env:TEST_DATABASE_URL="postgresql://flowercheck:пароль@localhost:5433/flowercheck"; python -m pytest -q
Каждый тест получает свою временную схему, после теста она удаляется.
"""

import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer

from flowercheck import users
from flowercheck.db import close_matching
from flowercheck.auth import CSRF_COOKIE, Auth, TokenService
from flowercheck.users import UserStore, hash_password

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
SECRET = "test-secret-" + "x" * 60  # ≥ 64 байт: тест подписывает и HS512
PASSWORD = "Tulpan2026"


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch):
    """В тестах — лёгкие параметры scrypt, чтобы не ждать по 0,3 с на каждый хэш."""
    monkeypatch.setattr(users, "SCRYPT", {"n": 2 ** 10, "r": 8, "p": 1})


def _with_schema(url: str, schema: str) -> str:
    """Адрес PostgreSQL, в котором все таблицы создаются в отдельной схеме."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "options"] + [("options", f"-csearch_path={schema}")]
    return urlunsplit(parts._replace(query=urlencode(query)))


@pytest.fixture
def db_target(tmp_path):
    """db_target("orders") → куда тест кладёт данные: файл SQLite или временная схема PostgreSQL."""
    if not TEST_DATABASE_URL:
        yield lambda name: tmp_path / f"{name}.db"
        return
    import psycopg
    from psycopg import sql

    schemas = []

    def make(name: str) -> str:
        schema = f"test_{uuid4().hex[:12]}_{name}"
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        schemas.append(schema)
        return _with_schema(TEST_DATABASE_URL, schema)

    yield make
    for schema in schemas:
        close_matching(schema)
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def auth(db_target):
    return Auth(UserStore(db_target("users")), TokenService(SECRET),
                me_extra=lambda: {"currency": "₸"})


def add_user(auth: Auth, username: str, role: str, status: str = "active", password: str = PASSWORD):
    return auth.users.create(username, username.capitalize(), hash_password(password), role, status)


async def start(app) -> TestClient:
    client = TestClient(TestServer(app))
    await client.start_server()
    return client


def cookie(client: TestClient, name: str, path: str = "/") -> str | None:
    morsel = client.session.cookie_jar.filter_cookies(client.make_url(path)).get(name)
    return morsel.value if morsel else None


async def login_as(client: TestClient, username: str, password: str = PASSWORD) -> dict:
    """Входит заново (с чистыми cookie) и возвращает заголовок с CSRF-токеном."""
    client.session.cookie_jar.clear()
    r = await client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status == 200, await r.text()
    return {"X-CSRF-Token": cookie(client, CSRF_COOKIE)}
