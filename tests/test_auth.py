"""Тесты авторизации: пароли, JWT, регистрация, вход, роли, CSRF, обновление и отзыв токенов."""

import asyncio
import base64
import json
from datetime import timedelta

import jwt
import pytest

from conftest import PASSWORD, SECRET, add_user, cookie, login_as, start
from flowercheck import auth as auth_module
from flowercheck import users
from flowercheck.auth import ACCESS_COOKIE, REFRESH_COOKIE, TokenService, public, safe_next
from flowercheck.storage import OrderStore
from flowercheck.users import hash_password, needs_rehash, verify_password
from flowercheck.validation import FieldErrors, RegisterIn
from flowercheck.web import make_app


@pytest.fixture
def app(db_target, auth):
    return make_app(OrderStore(db_target("orders")), auth)


def run(coro_fn, app):
    async def main():
        client = await start(app)
        try:
            await coro_fn(client)
        finally:
            await client.close()
    asyncio.run(main())


# --- пароли ---------------------------------------------------------------------------

def test_password_hashing():
    stored = hash_password("Rozy2026!")
    assert stored.startswith("scrypt$") and "Rozy2026" not in stored
    assert verify_password("Rozy2026!", stored)
    assert not verify_password("rozy2026!", stored)
    assert hash_password("Rozy2026!") != stored  # у каждого хэша своя соль
    assert not verify_password("x", "мусор") and not verify_password("x", "md5$1$2$3$4$5")
    assert not needs_rehash(stored)
    assert needs_rehash(stored.replace("$1024$", "$512$"))


# --- JWT ------------------------------------------------------------------------------

def _user(role="admin", tv=0):
    return users.User(7, "ulan", "Улан", None, role, "active", tv, "2026-01-01", None)


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


def test_jwt_valid_and_forged():
    tokens = TokenService(SECRET)
    access = tokens.access(_user(), "csrf-1")
    claims = tokens.decode(access, "access")
    assert claims["sub"] == "7" and claims["role"] == "admin" and claims["csrf"] == "csrf-1"

    header, payload, signature = access.split(".")
    # подменили роль в теле — подпись не сходится
    body = json.loads(base64.urlsafe_b64decode(payload + "=="))
    assert tokens.decode(f"{header}.{_b64({**body, 'sub': '1'})}.{signature}", "access") is None
    # alg=none — классическая атака на JWT
    assert tokens.decode(f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{payload}.", "access") is None
    # тот же ключ, но другой алгоритм
    assert tokens.decode(jwt.encode(body, SECRET, algorithm="HS512"), "access") is None
    # чужой ключ
    assert TokenService("другой-ключ-" + "y" * 40).decode(access, "access") is None
    # refresh-токен нельзя выдать за access и наоборот
    refresh, _ = tokens.refresh(_user())
    assert tokens.decode(refresh, "access") is None and tokens.decode(access, "refresh") is None
    # просроченный
    expired = TokenService(SECRET, access_ttl=timedelta(minutes=-1)).access(_user(), "c")
    assert tokens.decode(expired, "access") is None
    # без обязательных полей и слишком длинный
    assert tokens.decode(jwt.encode({"sub": "7", "type": "access"}, SECRET, algorithm="HS256"), "access") is None
    assert tokens.decode("a" * 5000, "access") is None and tokens.decode(None, "access") is None


def test_short_secret_rejected():
    with pytest.raises(ValueError):
        TokenService("короткий")


# --- проверка формы --------------------------------------------------------------------

def test_register_validation():
    ok = RegisterIn.parse({"full_name": "  Айгерим   Сапарова ", "username": " Aigerim.S ",
                           "phone": "8 (701) 123-45-67", "password": "Rozy2026!", "role": "florist"})
    assert ok.full_name == "Айгерим Сапарова" and ok.username == "aigerim.s" and ok.phone == "+77011234567"

    def errors(**changes):
        data = {"full_name": "Анна Ким", "username": "anna", "password": "Rozy2026!", "role": "florist", **changes}
        with pytest.raises(FieldErrors) as e:
            RegisterIn.parse(data)
        return e.value.fields

    assert "full_name" in errors(full_name="<b>Анна</b>")
    assert "username" in errors(username="admin'--")
    assert "username" in errors(username="аня")  # только латиница
    assert "password" in errors(password="12345678")
    assert "password" in errors(password="password1")
    assert "password" in errors(password="anna2026x")  # содержит логин
    assert "phone" in errors(phone="12-34")
    assert "role" in errors(role="superuser")
    assert "role" in errors(role=1)  # строгие типы
    assert "is_admin" in errors(is_admin=True)  # лишние поля запрещены


# --- регистрация и вход ----------------------------------------------------------------

def test_register_first_admin_then_pending(app, auth):
    async def check(client):
        setup = await (await client.get("/api/auth/setup")).json()
        assert setup["first_user"] is True

        r = await client.post("/api/auth/register", json={
            "full_name": "Улан Админов", "username": "ulan", "password": PASSWORD, "role": "florist"})
        body = await r.json()
        assert r.status == 201 and body["status"] == "active" and body["user"]["role"] == "admin"
        assert cookie(client, ACCESS_COOKIE) and cookie(client, REFRESH_COOKIE, "/api/auth")
        set_cookie = r.headers.getall("Set-Cookie")
        access_line = next(c for c in set_cookie if c.startswith(ACCESS_COOKIE))
        assert "HttpOnly" in access_line and "SameSite=Strict" in access_line

        client.session.cookie_jar.clear()
        r = await client.post("/api/auth/register", json={
            "full_name": "Анна Ким", "username": "anna", "password": "Rozy2026!", "role": "admin"})
        assert r.status == 201 and (await r.json())["status"] == "pending"
        assert cookie(client, ACCESS_COOKIE) is None  # заявке сессию не дают

        r = await client.post("/api/auth/register", json={
            "full_name": "Анна Ли", "username": "ANNA", "password": "Rozy2026!", "role": "florist"})
        assert r.status == 409 and "username" in (await r.json())["fields"]

        r = await client.post("/api/auth/login", json={"username": "anna", "password": "Rozy2026!"})
        assert r.status == 403 and (await r.json())["code"] == "pending"

    run(check, app)
    assert auth.users.by_username("anna")[0].role == "admin"  # роль из заявки, но не активна


def test_first_admin_only_from_this_computer(app, monkeypatch):
    monkeypatch.setattr(auth_module, "LOCAL_ADDRESSES", set())

    async def check(client):
        r = await client.post("/api/auth/register", json={
            "full_name": "Чужой Человек", "username": "stranger", "password": PASSWORD, "role": "admin"})
        assert r.status == 403 and (await r.json())["code"] == "bootstrap_local_only"

    run(check, app)


def test_login_errors_are_identical(app, auth):
    add_user(auth, "olga", "florist")

    async def check(client):
        wrong_pw = await client.post("/api/auth/login", json={"username": "olga", "password": "Neverno123"})
        no_user = await client.post("/api/auth/login", json={"username": "nobody", "password": "Neverno123"})
        assert wrong_pw.status == no_user.status == 401
        assert await wrong_pw.json() == await no_user.json()  # не выдаём, существует ли логин

        await login_as(client, "OLGA")  # логин без учёта регистра
        me = await (await client.get("/api/auth/me")).json()
        assert me["user"]["username"] == "olga" and "password_hash" not in me["user"]
        assert me["permissions"] == ["orders:read", "orders:update"] and me["currency"] == "₸"

    run(check, app)


def test_login_rate_limit(app, auth):
    add_user(auth, "olga", "florist")

    async def check(client):
        for _ in range(5):
            r = await client.post("/api/auth/login", json={"username": "olga", "password": "Neverno123"})
            assert r.status == 401
        r = await client.post("/api/auth/login", json={"username": "olga", "password": PASSWORD})
        assert r.status == 429 and int(r.headers["Retry-After"]) > 0  # даже верный пароль — подождать

    run(check, app)


# --- роли ------------------------------------------------------------------------------

def test_role_permissions(app, auth):
    for name, role in (("florist", "florist"), ("manager", "manager"), ("boss", "admin")):
        add_user(auth, name, role)
    expected = {
        #             today orders stats export users
        "florist": (200, 200, 403, 403, 403),
        "manager": (200, 200, 200, 200, 403),
        "boss":    (200, 200, 200, 200, 200),
    }

    async def check(client):
        for name, codes in expected.items():
            await login_as(client, name)
            got = tuple([(await client.get(p)).status for p in
                         ("/api/today", "/api/orders", "/api/stats", "/export.csv", "/api/users")])
            assert got == codes, name
        await login_as(client, "florist")
        page = await client.get("/admin/users", allow_redirects=False)
        assert page.status == 302 and page.headers["Location"] == "/"

    run(check, app)


def test_admin_manages_users(app, auth):
    admin = add_user(auth, "boss", "admin")
    anna = add_user(auth, "anna", "manager", status="pending")

    async def check(client):
        csrf = await login_as(client, "boss")
        listing = await (await client.get("/api/users")).json()
        assert [u["username"] for u in listing["users"]][0] == "anna"  # заявки сверху

        r = await client.patch(f"/api/users/{anna.id}", json={"status": "active", "role": "florist"}, headers=csrf)
        assert r.status == 200 and (await r.json())["user"]["role"] == "florist"

        r = await client.patch(f"/api/users/{admin.id}", json={"role": "florist"}, headers=csrf)
        assert r.status == 400 and (await r.json())["code"] == "self_change"
        r = await client.patch(f"/api/users/{anna.id}", json={"role": "god"}, headers=csrf)
        assert r.status == 422
        r = await client.patch(f"/api/users/{anna.id}", json={}, headers=csrf)
        assert r.status == 422
        assert (await client.patch("/api/users/999", json={"status": "blocked"}, headers=csrf)).status == 404
        assert (await client.delete(f"/api/users/{admin.id}", headers=csrf)).status == 400
        assert (await client.delete(f"/api/users/{anna.id}", headers=csrf)).status == 200
        assert auth.users.get(anna.id) is None

    run(check, app)


# --- CSRF и сессии ---------------------------------------------------------------------

def test_csrf_required_for_cookie_sessions(app, auth):
    add_user(auth, "boss", "admin")
    anna = add_user(auth, "anna", "florist", status="pending")

    async def check(client):
        csrf = await login_as(client, "boss")
        r = await client.patch(f"/api/users/{anna.id}", json={"status": "active"})
        assert r.status == 403 and (await r.json())["code"] == "csrf"
        r = await client.patch(f"/api/users/{anna.id}", json={"status": "active"}, headers={"X-CSRF-Token": "чужой"})
        assert r.status == 403
        # запрос с чужого сайта — отклоняется ещё до проверки токена
        r = await client.patch(f"/api/users/{anna.id}", json={"status": "active"},
                               headers={**csrf, "Origin": "https://evil.example"})
        assert r.status == 403 and (await r.json())["code"] == "bad_origin"
        r = await client.post("/api/auth/login", json={"username": "boss", "password": PASSWORD},
                              headers={"Sec-Fetch-Site": "cross-site"})
        assert r.status == 403
        r = await client.patch(f"/api/users/{anna.id}", json={"status": "active"}, headers=csrf)
        assert r.status == 200

    run(check, app)


def test_bearer_token_for_scripts(app, auth):
    user = add_user(auth, "manager", "manager")
    token = auth.tokens.access(user, "unused")

    async def check(client):
        r = await client.get("/api/stats", headers={"Authorization": f"Bearer {token}"})
        assert r.status == 200
        r = await client.get("/api/stats", headers={"Authorization": "Bearer " + token[:-3] + "abc"})
        assert r.status == 401

    run(check, app)


def test_refresh_rotation_and_theft_detection(app, auth, monkeypatch):
    add_user(auth, "olga", "florist")

    async def check(client):
        await login_as(client, "olga")
        stolen = cookie(client, REFRESH_COOKIE, "/api/auth")
        r = await client.post("/api/auth/refresh", json={})
        assert r.status == 200
        fresh_access = cookie(client, ACCESS_COOKIE)
        assert cookie(client, REFRESH_COOKIE, "/api/auth") != stolen  # одноразовый: выдан новый

        # старый токен предъявили сразу (вторая вкладка) — просто 401, без паники
        r = await client.post("/api/auth/refresh", json={}, cookies={REFRESH_COOKIE: stolen})
        assert r.status == 401
        assert (await client.get("/api/today", headers={"Authorization": f"Bearer {fresh_access}"})).status == 200

        # тот же старый токен позже — это кража: закрываются все сессии
        monkeypatch.setattr(users, "REUSE_GRACE", timedelta(0))
        r = await client.post("/api/auth/refresh", json={}, cookies={REFRESH_COOKIE: stolen})
        assert r.status == 401
        assert (await client.get("/api/today", headers={"Authorization": f"Bearer {fresh_access}"})).status == 401

    run(check, app)


def test_block_and_logout_end_sessions(app, auth):
    add_user(auth, "boss", "admin")
    olga = add_user(auth, "olga", "florist")

    async def check(client):
        await login_as(client, "olga")
        olga_access = cookie(client, ACCESS_COOKIE)
        assert (await client.get("/api/today")).status == 200

        csrf = await login_as(client, "boss")
        r = await client.patch(f"/api/users/{olga.id}", json={"status": "blocked"}, headers=csrf)
        assert r.status == 200
        # токен ещё не истёк, но заблокированному уже ничего не отдают
        assert (await client.get("/api/today", headers={"Authorization": f"Bearer {olga_access}"})).status == 401
        r = await client.post("/api/auth/login", json={"username": "olga", "password": PASSWORD})
        assert r.status == 403 and (await r.json())["code"] == "blocked"

        refresh = cookie(client, REFRESH_COOKIE, "/api/auth")
        r = await client.post("/api/auth/logout", json={}, headers=csrf)
        assert r.status == 200 and cookie(client, ACCESS_COOKIE) is None
        assert (await client.get("/api/auth/me")).status == 401
        r = await client.post("/api/auth/refresh", json={}, cookies={REFRESH_COOKIE: refresh})
        assert r.status == 401  # refresh-токен после выхода отозван

    run(check, app)


def test_route_without_rule_is_closed(db_target, auth):
    from aiohttp import web

    app = make_app(OrderStore(db_target("orders")), auth)

    async def forgotten(_):
        return web.Response(text="секрет")

    async def opened(_):
        return web.Response(text="для всех")

    app.router.add_get("/api/forgotten", forgotten)
    app.router.add_get("/api/open", public(opened))
    user = add_user(auth, "boss", "admin")

    async def check(client):
        r = await client.get("/api/forgotten", headers={"Authorization": f"Bearer {auth.tokens.access(user, 'x')}"})
        assert r.status == 403 and (await r.json())["code"] == "no_rule"
        assert (await client.get("/api/open")).status == 200

    run(check, app)


def test_safe_next():
    assert safe_next("/admin/users") == "/admin/users"
    for bad in ("//evil.com", "https://evil.com", "/\\evil.com", "javascript:alert(1)", None, ""):
        assert safe_next(bad) == "/"
