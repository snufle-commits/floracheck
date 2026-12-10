"""JWT-авторизация веб-панели: регистрация, вход, обновление и отзыв токенов, роли.

Как устроено:
- после входа сервер выдаёт два JWT (HS256): access на 15 минут и refresh на 7 дней. Оба лежат
  в cookie с флагами HttpOnly и SameSite=Strict: JavaScript страницы их не видит (XSS не украдёт),
  а чужой сайт не сможет отправить их вместе со своим запросом (CSRF);
- подпись проверяется строго: только алгоритм HS256 (подмена на «none» или RS256 не пройдёт),
  обязательны exp/iat/nbf/iss/aud/sub/jti, тип токена (access нельзя выдать за refresh и наоборот);
- refresh-токены одноразовые и хранятся в базе: при обновлении старый отзывается (ротация),
  повторное предъявление отозванного — признак кражи, и все сессии пользователя закрываются;
- в access-токене есть версия (tv). Смена роли, блокировка и «выйти везде» увеличивают версию
  у пользователя — все выданные раньше токены перестают работать сразу, а не через 15 минут.
  Роль на каждом запросе берётся из базы, а не из токена;
- запросы, меняющие данные, кроме Origin проверяются подписанным CSRF-токеном: он записан
  в access-токен и должен совпасть с заголовком X-CSRF-Token;
- вход и регистрация ограничены по частоте (подбор пароля), ответ на неверный логин и неверный
  пароль одинаковый и занимает одинаковое время.

Каждый маршрут обязан объявить правило доступа (@public или @requires); маршрут без правила
закрыт для всех — забытая проверка не превращается в открытую дыру.
"""

import asyncio
import hmac
import ipaddress
import logging
import os
import secrets
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import jwt
from aiohttp import web

from .security import JSON_BODY, UNSAFE_METHODS, ApiError, client_ip, json_response
from .users import (ROLES, User, UsernameTaken, UserStore, can, dummy_hash, hash_password, needs_rehash,
                    permissions_for, verify_password)
from .validation import FieldErrors, LoginIn, RegisterIn, UserPatch

log = logging.getLogger("flowercheck.auth")

ALGORITHM = "HS256"
ISSUER = "flowercheck"
AUDIENCE = "flowercheck-panel"
MAX_TOKEN_LEN = 4096
ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE = "fc_access", "fc_refresh", "fc_csrf"
CSRF_HEADER = "X-CSRF-Token"
LOCAL_ADDRESSES = {"127.0.0.1", "::1", "localhost"}
SAFE_NEXT = ("/", "/board", "/admin/users")  # куда можно вернуть после входа — без открытых редиректов

_Key = getattr(web, "RequestKey", None)
USER = _Key("user", object) if _Key else "user"        # текущий сотрудник (users.User) или None
CLAIMS = _Key("claims", dict) if _Key else "claims"   # проверенные данные access-токена


# --- JWT --------------------------------------------------------------------------------------

class TokenService:
    def __init__(self, secret: str, access_ttl: timedelta = timedelta(minutes=15),
                 refresh_ttl: timedelta = timedelta(days=7)):
        if len(secret.encode()) < 32:
            raise ValueError("JWT_SECRET слишком короткий: нужно не меньше 32 символов")
        self._secret = secret
        self.access_ttl, self.refresh_ttl = access_ttl, refresh_ttl

    def _encode(self, claims: dict, ttl: timedelta) -> tuple[str, dict]:
        now = datetime.now(timezone.utc)
        payload = {"iss": ISSUER, "aud": AUDIENCE, "iat": now, "nbf": now, "exp": now + ttl,
                   "jti": secrets.token_urlsafe(16), **claims}
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM), payload

    def access(self, user: User, csrf: str) -> str:
        return self._encode({"sub": str(user.id), "role": user.role, "tv": user.token_version,
                             "type": "access", "csrf": csrf}, self.access_ttl)[0]

    def refresh(self, user: User) -> tuple[str, dict]:
        return self._encode({"sub": str(user.id), "tv": user.token_version, "type": "refresh"}, self.refresh_ttl)

    def decode(self, token: str | None, kind: str) -> dict | None:
        """Проверенные данные токена или None — если подпись, срок, издатель, тип хоть в чём-то не те."""
        if not token or len(token) > MAX_TOKEN_LEN:
            return None
        try:
            claims = jwt.decode(
                token, self._secret, algorithms=[ALGORITHM], audience=AUDIENCE, issuer=ISSUER, leeway=5,
                options={"require": ["exp", "iat", "nbf", "iss", "aud", "sub", "jti", "type", "tv"]})
        except jwt.PyJWTError:
            return None
        if claims.get("type") != kind or not str(claims["sub"]).isdigit() or not isinstance(claims["tv"], int):
            return None
        if kind == "access" and not isinstance(claims.get("csrf"), str):
            return None
        return claims


def load_secret(explicit: str | None, folder: Path) -> str:
    """JWT_SECRET из .env, иначе случайный ключ, сохранённый рядом с базой (data/.jwt_secret)."""
    if explicit:
        return explicit
    path = folder / ".jwt_secret"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    folder.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_urlsafe(48)
    path.write_text(secret, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    log.warning("JWT_SECRET не задан — создан случайный ключ в %s (не публикуйте этот файл)", path)
    return secret


# --- ограничение частоты -------------------------------------------------------------------

class RateLimiter:
    """Не больше limit событий за window секунд на ключ (IP, IP+логин)."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._events: dict[str, deque] = {}

    def _recent(self, key: str, now: float) -> deque:
        events = self._events.setdefault(key, deque())
        while events and events[0] <= now - self.window:
            events.popleft()
        return events

    def retry_after(self, key: str) -> int:
        """0 — можно; иначе сколько секунд подождать."""
        now = time.monotonic()
        events = self._recent(key, now)
        if len(events) < self.limit:
            return 0
        return max(1, int(events[0] + self.window - now) + 1)

    def add(self, key: str):
        now = time.monotonic()
        self._recent(key, now).append(now)
        if len(self._events) > 10_000:  # не даём забить память случайными ключами
            for k in [k for k, v in self._events.items() if not self._recent(k, now)]:
                del self._events[k]

    def hit(self, key: str) -> int:
        retry = self.retry_after(key)
        if not retry:
            self.add(key)
        return retry

    def reset(self, key: str):
        self._events.pop(key, None)


def _too_many(retry: int) -> ApiError:
    minutes = max(1, round(retry / 60))
    return ApiError(429, f"Слишком много попыток. Повторите через {minutes} мин.", "rate_limited",
                    headers={"Retry-After": str(retry)}, retry_after=retry)


# --- правила доступа к маршрутам ---------------------------------------------------------------

@dataclass(frozen=True)
class Rule:
    public: bool = False
    permission: str | None = None
    page: bool = False  # HTML-страница: без входа — переадресация на /login, а не JSON 401


_RULE = "_fc_access_rule"


def public(handler):
    setattr(handler, _RULE, Rule(public=True))
    return handler


def requires(permission: str | None = None, *, page: bool = False):
    """Нужен вход; permission — ещё и право роли (см. users.PERMISSIONS)."""
    def decorate(handler):
        setattr(handler, _RULE, Rule(permission=permission, page=page))
        return handler
    return decorate


def _validated(model, data):
    try:
        return model.parse(data)
    except FieldErrors as e:
        raise ApiError(422, "Проверьте поля формы", "validation", fields=e.fields)


class Auth:
    def __init__(self, users: UserStore, tokens: TokenService, cookie_secure: str = "auto",
                 me_extra: Callable[[], dict] | None = None, local_networks: tuple[str, ...] = ()):
        self.users, self.tokens = users, tokens
        # адреса, которые считаются «этим компьютером» (в Docker запросы с хоста приходят со шлюза сети)
        self.local_networks = tuple(ipaddress.ip_network(n, strict=False) for n in local_networks)
        self.cookie_secure = cookie_secure
        self.me_extra = me_extra or (lambda: {})
        self.login_ip = RateLimiter(30, 10 * 60)        # любых попыток входа с одного IP
        self.login_fail = RateLimiter(5, 15 * 60)       # неудачных попыток на пару IP + логин
        self.register_ip = RateLimiter(5, 60 * 60)      # регистраций с одного IP
        self.refresh_ip = RateLimiter(120, 10 * 60)

    @classmethod
    def from_config(cls, config, me_extra: Callable[[], dict] | None = None) -> "Auth":
        secret = load_secret(config.jwt_secret, config.users_db.parent)
        tokens = TokenService(secret, timedelta(minutes=config.jwt_access_minutes),
                              timedelta(days=config.jwt_refresh_days))
        return cls(UserStore(config.database_url or config.users_db), tokens, config.cookie_secure, me_extra,
                   config.local_networks)

    def _is_local(self, ip: str) -> bool:
        if ip in LOCAL_ADDRESSES:
            return True
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return False
        return any(address in network for network in self.local_networks)

    # --- текущий пользователь -------------------------------------------------------------

    async def current_user(self, request: web.Request) -> tuple[User | None, dict]:
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            token, via = header[7:].strip(), "bearer"  # для скриптов и тестов; CSRF им не грозит
        else:
            token, via = request.cookies.get(ACCESS_COOKIE), "cookie"
        claims = self.tokens.decode(token, "access")
        if not claims:
            return None, {}
        user = await asyncio.to_thread(self.users.get, int(claims["sub"]))
        if user is None or user.status != "active" or user.token_version != claims["tv"]:
            return None, {}
        return user, {**claims, "via": via}

    @web.middleware
    async def middleware(self, request: web.Request, handler):
        match = request.match_info
        if match.http_exception is not None:  # 404 / 405 — пусть ответит aiohttp
            return await handler(request)
        if isinstance(match.route.resource, web.StaticResource):
            rule = Rule(public=True)
        else:
            rule = getattr(match.handler, _RULE, None)
        if rule is None:
            log.error("Маршрут %s %s без правила доступа — закрыт", request.method, request.path)
            raise ApiError(403, "Доступ закрыт", "no_rule")

        user, claims = await self.current_user(request)
        request[USER], request[CLAIMS] = user, claims
        if rule.public:
            return await handler(request)
        if user is None:
            if rule.page:
                raise web.HTTPFound(f"/login?next={quote(request.path, safe='/')}")
            raise ApiError(401, "Войдите в систему", "unauthorized")
        if rule.permission and not can(user.role, rule.permission):
            if rule.page:
                raise web.HTTPFound("/")
            log.warning("Нет права %s у %s (%s) для %s %s", rule.permission, user.username, user.role,
                        request.method, request.path)
            raise ApiError(403, "Недостаточно прав для этого действия", "forbidden")
        if request.method in UNSAFE_METHODS and claims["via"] == "cookie":
            sent = request.headers.get(CSRF_HEADER, "")
            if not hmac.compare_digest(sent.encode(), claims["csrf"].encode()):
                raise ApiError(403, "Нет CSRF-токена — обновите страницу", "csrf")
        return await handler(request)

    # --- cookie ---------------------------------------------------------------------------

    def _secure(self, request: web.Request) -> bool:
        if self.cookie_secure in ("1", "true", "yes"):
            return True
        if self.cookie_secure in ("0", "false", "no"):
            return False
        return request.secure

    async def _start_session(self, request: web.Request, response: web.Response, user: User):
        csrf = secrets.token_urlsafe(32)
        access = self.tokens.access(user, csrf)
        refresh, payload = self.tokens.refresh(user)
        await asyncio.to_thread(self.users.add_refresh, payload["jti"], user.id, payload["exp"],
                                request.headers.get("User-Agent"))
        self._set_cookies(request, response, access, refresh, csrf)

    def _set_cookies(self, request, response, access: str, refresh: str, csrf: str):
        secure = self._secure(request)
        access_age = int(self.tokens.access_ttl.total_seconds())
        refresh_age = int(self.tokens.refresh_ttl.total_seconds())
        response.set_cookie(ACCESS_COOKIE, access, max_age=access_age, path="/", httponly=True,
                            samesite="Strict", secure=secure)
        # refresh уходит только на /api/auth — к остальным запросам он не прикладывается
        response.set_cookie(REFRESH_COOKIE, refresh, max_age=refresh_age, path="/api/auth", httponly=True,
                            samesite="Strict", secure=secure)
        # CSRF-токен читает JavaScript страницы и повторяет в заголовке X-CSRF-Token
        response.set_cookie(CSRF_COOKIE, csrf, max_age=refresh_age, path="/", httponly=False,
                            samesite="Strict", secure=secure)

    @staticmethod
    def _clear_cookies(response: web.Response):
        response.del_cookie(ACCESS_COOKIE, path="/")
        response.del_cookie(REFRESH_COOKIE, path="/api/auth")
        response.del_cookie(CSRF_COOKIE, path="/")

    def _session_json(self, user: User) -> dict:
        return {"user": user.public(), "permissions": permissions_for(user.role), **self.me_extra()}

    # --- обработчики ----------------------------------------------------------------------

    @public
    async def setup_info(self, request: web.Request):
        """Для страницы регистрации: первый ли это пользователь (станет администратором)."""
        first = await asyncio.to_thread(self.users.count) == 0
        return json_response({"first_user": first, "local": self._is_local(client_ip(request)),
                              "roles": ROLES})

    @public
    async def register(self, request: web.Request):
        ip = client_ip(request)
        if retry := self.register_ip.hit(ip):
            raise _too_many(retry)
        data = _validated(RegisterIn, request[JSON_BODY])

        first = await asyncio.to_thread(self.users.count) == 0
        if first and not self._is_local(ip):
            raise ApiError(403, "Первого администратора можно создать только на компьютере, где запущена "
                                "панель (http://127.0.0.1), или командой python -m flowercheck.users create-admin",
                           "bootstrap_local_only")
        role, status = ("admin", "active") if first else (data.role, "pending")
        password_hash = await asyncio.to_thread(hash_password, data.password)
        try:
            user = await asyncio.to_thread(self.users.create, data.username, data.full_name, password_hash,
                                           role, status, data.phone)
        except UsernameTaken:
            raise ApiError(409, "Этот логин уже занят", "username_taken", fields={"username": "Этот логин уже занят"})
        log.info("Регистрация: %s (%s, %s) с %s", user.username, user.role, user.status, ip)

        if status == "active":  # первый пользователь — сразу входит администратором
            response = json_response({"status": "active", "first_user": True, **self._session_json(user)},
                                     status=201)
            await self._start_session(request, response, user)
            return response
        return json_response({"status": "pending", "first_user": False,
                              "message": "Заявка отправлена. Администратор подтвердит доступ"}, status=201)

    @public
    async def login(self, request: web.Request):
        ip = client_ip(request)
        if retry := self.login_ip.hit(ip):
            raise _too_many(retry)
        data = _validated(LoginIn, request[JSON_BODY])
        key = f"{ip}|{data.username}"
        if retry := self.login_fail.retry_after(key):
            raise _too_many(retry)

        found = await asyncio.to_thread(self.users.by_username, data.username)
        stored = found[1] if found else dummy_hash()
        ok = await asyncio.to_thread(verify_password, data.password, stored)
        if not found or not ok:
            self.login_fail.add(key)
            log.info("Неудачный вход: %r с %s", data.username, ip)
            raise ApiError(401, "Неверный логин или пароль", "bad_credentials")

        user = found[0]
        if user.status == "pending":
            raise ApiError(403, "Учётная запись ждёт подтверждения администратора", "pending")
        if user.status == "blocked":
            raise ApiError(403, "Учётная запись заблокирована. Обратитесь к администратору", "blocked")
        self.login_fail.reset(key)
        if needs_rehash(stored):
            await asyncio.to_thread(self.users.set_password_hash, user.id, hash_password(data.password))
        await asyncio.to_thread(self.users.touch_login, user.id)
        log.info("Вход: %s (%s) с %s", user.username, user.role, ip)

        response = json_response(self._session_json(user))
        await self._start_session(request, response, user)
        return response

    @public
    async def refresh(self, request: web.Request):
        if retry := self.refresh_ip.hit(client_ip(request)):
            raise _too_many(retry)
        claims = self.tokens.decode(request.cookies.get(REFRESH_COOKIE), "refresh")
        user = claims and await asyncio.to_thread(self.users.get, int(claims["sub"]))
        if not user or user.status != "active" or user.token_version != claims["tv"]:
            return self._expired()

        new_refresh, payload = self.tokens.refresh(user)
        result = await asyncio.to_thread(self.users.rotate_refresh, claims["jti"], payload["jti"], user.id,
                                         payload["exp"], request.headers.get("User-Agent"))
        if result == "reused":
            await asyncio.to_thread(self.users.revoke_all, user.id)
            log.warning("Повторно предъявлен отозванный refresh-токен %s — все сессии закрыты", user.username)
            return self._expired()
        if result != "ok":
            return self._expired(clear=result != "race")

        csrf = secrets.token_urlsafe(32)
        response = json_response(self._session_json(user))
        self._set_cookies(request, response, self.tokens.access(user, csrf), new_refresh, csrf)
        return response

    def _expired(self, clear: bool = True) -> web.Response:
        response = json_response({"error": "Сессия истекла — войдите снова", "code": "session_expired"}, status=401)
        if clear:
            self._clear_cookies(response)
        return response

    @public
    async def logout(self, request: web.Request):
        claims = self.tokens.decode(request.cookies.get(REFRESH_COOKIE), "refresh")
        if claims:
            await asyncio.to_thread(self.users.revoke_refresh, claims["jti"])
        response = json_response({"ok": True})
        self._clear_cookies(response)
        return response

    @requires()
    async def me(self, request: web.Request):
        return json_response(self._session_json(request[USER]))

    # --- администратор: сотрудники --------------------------------------------------------

    @requires("users:manage")
    async def list_users(self, request: web.Request):
        users = await asyncio.to_thread(self.users.all)
        return json_response({"users": [u.public() for u in users], "me": request[USER].id,
                              "roles": ROLES})

    async def _target(self, request: web.Request) -> User:
        user_id = int(request.match_info["id"])  # маршрут пропускает только цифры
        target = await asyncio.to_thread(self.users.get, user_id)
        if target is None:
            raise ApiError(404, "Сотрудник не найден", "not_found")
        if target.id == request[USER].id:
            raise ApiError(400, "Свою роль и доступ может изменить только другой администратор", "self_change")
        return target

    async def _keeps_an_admin(self, target: User, removing: bool):
        if removing and target.role == "admin" and target.status == "active":
            if await asyncio.to_thread(self.users.count_active_admins) <= 1:
                raise ApiError(400, "Нельзя убрать последнего администратора", "last_admin")

    @requires("users:manage")
    async def update_user(self, request: web.Request):
        data = _validated(UserPatch, request[JSON_BODY])
        target = await self._target(request)
        await self._keeps_an_admin(target, (data.role not in (None, "admin")) or data.status == "blocked")
        updated = await asyncio.to_thread(self.users.update, target.id, role=data.role, status=data.status)
        log.info("%s изменил сотрудника %s: роль %s → %s, статус %s → %s", request[USER].username,
                 target.username, target.role, updated.role, target.status, updated.status)
        return json_response({"user": updated.public()})

    @requires("users:manage")
    async def delete_user(self, request: web.Request):
        target = await self._target(request)
        await self._keeps_an_admin(target, True)
        await asyncio.to_thread(self.users.delete, target.id)
        log.info("%s удалил сотрудника %s", request[USER].username, target.username)
        return json_response({"ok": True})

    def routes(self) -> list[web.RouteDef]:
        return [
            web.get("/api/auth/setup", self.setup_info),
            web.post("/api/auth/register", self.register),
            web.post("/api/auth/login", self.login),
            web.post("/api/auth/refresh", self.refresh),
            web.post("/api/auth/logout", self.logout),
            web.get("/api/auth/me", self.me),
            web.get("/api/users", self.list_users),
            web.patch(r"/api/users/{id:\d{1,9}}", self.update_user),
            web.delete(r"/api/users/{id:\d{1,9}}", self.delete_user),
        ]


def safe_next(value: str | None) -> str:
    """Адрес возврата после входа — только из белого списка (никаких //evil.com)."""
    return value if value in SAFE_NEXT else "/"
