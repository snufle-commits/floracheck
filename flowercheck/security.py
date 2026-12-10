"""Защитный слой веб-панели: middleware aiohttp против SQL-инъекций, XSS и CSRF.

Основная защита заложена в самом коде, middleware — второй эшелон (defense in depth):

SQL-инъекции
  • все запросы к SQLite параметризованные (storage.py, users.py): значения передаются отдельно
    от текста SQL, имена колонок — только из белых списков;
  • входные данные проходят строгую проверку формата (validation.py, белые списки);
  • input_guard дополнительно отсекает запросы с сигнатурами инъекций в пути, параметрах
    и полях JSON: «' OR 1=1», UNION SELECT, «; DROP TABLE», комментарии SQL, sleep() и т. п.

XSS
  • страницы выводят данные только через textContent или экранирование (esc());
  • строгая Content-Security-Policy: скрипты только со своего сайта, inline-скрипты запрещены;
  • JSON-ответы экранируют «<», «>», «&» (\\u003c…), отдаются с nosniff — браузер не примет их за HTML;
  • токены лежат в HttpOnly-cookie — даже внедрённый скрипт не сможет их прочитать;
  • input_guard отсекает <script>, javascript:, onerror= и т. п. (в т. ч. URL- и HTML-кодированные).

CSRF и кликджекинг
  • cookie SameSite=Strict, проверка Origin / Sec-Fetch-Site у запросов, меняющих данные,
    подписанный CSRF-токен (см. auth.py), запрет показа во фрейме.
"""

import html
import json
import logging
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from aiohttp import web

log = logging.getLogger("flowercheck.security")

# ключи данных запроса: в новых aiohttp — типизированные, в старых — строки
_Key = getattr(web, "RequestKey", None)
JSON_BODY = _Key("json", object) if _Key else "json"  # разобранное и проверенное тело запроса

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
MAX_URL = 2048
MAX_PARAMS = 20
MAX_PARAM_LEN = 512
MAX_JSON_BYTES = 16 * 1024
MAX_JSON_DEPTH = 4
MAX_JSON_ITEMS = 50
CLIENT_MAX_SIZE = 64 * 1024  # больше aiohttp не примет вообще

CSP = "; ".join([
    "default-src 'none'",
    "script-src 'self'",                     # никаких inline-скриптов и eval
    "style-src 'self' 'unsafe-inline'",      # стили-атрибуты в разметке; скрипты это не открывает
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "object-src 'none'",
])
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

# NUL и управляющие символы (кроме табуляции и переводов строки) — частый приём обхода фильтров
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

SQLI = re.compile(r"""
    (?:['"`)])\s*(?:or|and|xor|\|\||&&)\s+[\w'"(]+\s*(?:=|<|>|\blike\b|\bis\b|\bin\b)   # ' OR 1=1, ' AND 'a'='a
  | (?:['"`)])\s*(?:or|and)\s+(?:true|false|not)\b
  | \b(?:or|and)\s+(\d+)\s*=\s*\1\b                       # OR 1=1 без кавычек
  | \bunion\b(?:\s+(?:all|distinct))?\s+select\b
  | \bselect\b[\s\S]{1,200}?\bfrom\b
  | \binsert\s+into\b
  | \bdelete\s+from\b
  | \bupdate\s+[\w"`\[\]]+\s+set\b
  | \b(?:drop|alter|create|truncate|rename)\s+(?:table|database|index|view|trigger|column)\b
  | ;\s*(?:select|insert|update|delete|drop|alter|create|attach|detach|pragma|exec|declare|shutdown)\b
  | \b(?:attach|detach)\s+database\b
  | \bpragma\s+\w+
  | \b(?:sleep|benchmark|pg_sleep|load_extension|randomblob|sqlite_version|char|hex)\s*\(
  | \bwaitfor\s+delay\b
  | \binformation_schema\b|\bsqlite_(?:master|schema|sequence)\b
  | ['"`]\s*(?:--|\#|/\*|;)                               # закрыть строку и отрезать хвост запроса
  | /\*[\s\S]*?\*/                                          # комментарии внутри запроса
""", re.IGNORECASE | re.VERBOSE)

XSS = re.compile(r"""
    <\s*/?\s*(?:script|iframe|frame|frameset|object|embed|applet|svg|math|img|image|video|audio|source
               |link|meta|style|base|form|input|button|body|html|textarea|select|details|marquee
               |template|noscript|xml|portal)\b
  | \bon[a-z]{3,}\s*=                                       # onerror=, onload=, onclick=
  | (?:java|vb|live)script\s*:
  | data\s*:\s*(?:text/html|application/(?:x-)?javascript|image/svg)
  | \bexpression\s*\(
  | \bsrcdoc\s*=
  | \\(?:u00)?3c|\\x3c                                     # «<», закодированная для JS
""", re.IGNORECASE | re.VERBOSE)


class ApiError(Exception):
    """Ошибка API → JSON {"error": текст для человека, "code": код для программы}."""

    def __init__(self, status: int, message: str, code: str, headers: dict | None = None, **extra):
        super().__init__(message)
        self.status, self.message, self.code, self.headers, self.extra = status, message, code, headers, extra


def safe_dumps(data) -> str:
    """JSON без сырых «<», «>», «&» и разделителей строк JS: даже вставленный в HTML,
    ответ не сможет закрыть тег </script> или начать новый."""
    return (json.dumps(data, ensure_ascii=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def json_response(data, status: int = 200, headers: dict | None = None) -> web.Response:
    return web.json_response(data, status=status, headers=headers, dumps=safe_dumps)


def error_response(status: int, message: str, code: str, headers: dict | None = None, **extra) -> web.Response:
    return json_response({"error": message, "code": code, **extra}, status=status, headers=headers)


def client_ip(request: web.Request) -> str:
    # X-Forwarded-For не доверяем: его может подделать кто угодно
    return request.remote or "unknown"


# --- поиск атак во входных данных -----------------------------------------------------------

def _variants(value: str) -> set[str]:
    """Значение в разных декодированиях: так ловится %3Cscript%3E, &lt;script&gt;, ＜script＞ и т. п."""
    seen, current = set(), value
    for _ in range(3):  # двойное и тройное URL-кодирование
        seen.add(current)
        decoded = unquote(current)
        if decoded == current:
            break
        current = decoded
    for v in list(seen):
        seen.add(html.unescape(v))
        seen.add(unicodedata.normalize("NFKC", v))  # полноширинные ＜ ＞ и т. п.
    return seen


def find_attack(value: str) -> str | None:
    """«sql» / «xss» / «control» — что подозрительного в строке, или None."""
    if CONTROL.search(value):
        return "control"
    for v in _variants(value):
        if CONTROL.search(v):
            return "control"
        if SQLI.search(v):
            return "sql"
        if XSS.search(v):
            return "xss"
    return None


def _scan_json(data, depth: int = 0, key: str = "") -> tuple[str, str] | None:
    if depth > MAX_JSON_DEPTH:
        return key or "body", "depth"
    if isinstance(data, dict):
        if len(data) > MAX_JSON_ITEMS:
            return key or "body", "size"
        for k, v in data.items():
            if (attack := find_attack(k)) or len(k) > 64:
                return k[:64], attack or "size"
            # пароль может содержать любые символы: в SQL он не попадает (хранится только хэш),
            # а на страницу не выводится никогда
            if "password" in k.lower():
                continue
            if found := _scan_json(v, depth + 1, k):
                return found
    elif isinstance(data, list):
        if len(data) > MAX_JSON_ITEMS:
            return key or "body", "size"
        for item in data:
            if found := _scan_json(item, depth + 1, key):
                return found
    elif isinstance(data, str) and (attack := find_attack(data)):
        return key or "body", attack
    return None


def _reject_constant(name):
    raise ValueError(f"{name} не допускается в JSON")


REASONS = {
    "control": "недопустимые управляющие символы",
    "sql": "похоже на SQL-инъекцию",
    "xss": "похоже на внедрение скрипта (XSS)",
    "depth": "слишком глубокая вложенность",
    "size": "слишком много данных",
}


def _blocked(request: web.Request, where: str, reason: str) -> web.Response:
    log.warning("Заблокирован запрос %s %s от %s: %s (%s)", request.method, request.path,
                client_ip(request), REASONS.get(reason, reason), where)
    return error_response(400, f"Запрос отклонён: {REASONS.get(reason, reason)} в поле «{where}»",
                          "bad_input", field=where)


# --- middleware -----------------------------------------------------------------------------

@web.middleware
async def security_headers(request: web.Request, handler):
    """Заголовки безопасности на каждом ответе и аккуратные ошибки без трассировок."""
    is_api = request.path.startswith("/api/")
    try:
        response = await handler(request)
    except ApiError as e:
        response = error_response(e.status, e.message, e.code, headers=e.headers, **e.extra)
    except web.HTTPException as exc:
        if is_api and exc.status >= 400:
            response = error_response(exc.status, _HTTP_MESSAGES.get(exc.status, exc.reason), f"http_{exc.status}",
                                      headers={k: v for k, v in exc.headers.items() if k in ("Allow", "Retry-After")})
        else:
            _apply_headers(exc.headers, request)
            raise
    except Exception:
        log.exception("Ошибка при обработке %s %s", request.method, request.path)
        response = (error_response(500, "Внутренняя ошибка сервера", "server_error") if is_api
                    else web.Response(status=500, text="Внутренняя ошибка сервера"))
    if not response.prepared:  # потоковый ответ уже отправил заголовки сам (apply_headers)
        _apply_headers(response.headers, request)
    return response


_HTTP_MESSAGES = {404: "Не найдено", 405: "Метод не поддерживается", 413: "Слишком большой запрос"}


def apply_headers(response: web.StreamResponse, request: web.Request):
    """Для потоковых ответов: заголовки безопасности до prepare()."""
    _apply_headers(response.headers, request)


def _apply_headers(headers, request: web.Request):
    for name, value in SECURITY_HEADERS.items():
        headers.setdefault(name, value)
    # статика может кэшироваться (с проверкой), всё остальное — персональные данные
    headers.setdefault("Cache-Control", "no-cache" if request.path.startswith("/static/") else "no-store")
    if request.secure:
        headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


@web.middleware
async def input_guard(request: web.Request, handler):
    """Проверка всего, что пришло от клиента, до того как оно попадёт в обработчик."""
    if len(request.raw_path) > MAX_URL:
        return error_response(414, "Слишком длинный адрес", "uri_too_long")
    if attack := find_attack(request.path):
        return _blocked(request, "адрес", attack)
    if len(request.query) > MAX_PARAMS:
        return _blocked(request, "параметры", "size")
    for key, value in request.query.items():
        if len(key) > 64 or len(value) > MAX_PARAM_LEN:
            return _blocked(request, key[:64], "size")
        if attack := find_attack(key) or find_attack(value):
            return _blocked(request, key[:64], attack)

    request[JSON_BODY] = None
    if request.method in UNSAFE_METHODS and request.body_exists:
        if request.content_type != "application/json":
            return error_response(415, "Ожидается Content-Type: application/json", "unsupported_media_type")
        if (request.content_length or 0) > MAX_JSON_BYTES:
            return error_response(413, "Слишком большой запрос", "too_large")
        raw = await request.read()
        if len(raw) > MAX_JSON_BYTES:
            return error_response(413, "Слишком большой запрос", "too_large")
        try:
            data = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)  # без NaN/Infinity
        except (UnicodeDecodeError, ValueError):
            return error_response(400, "Тело запроса — не корректный JSON в UTF-8", "bad_json")
        if found := _scan_json(data):
            return _blocked(request, *found)
        request[JSON_BODY] = data
    return await handler(request)


@web.middleware
async def origin_guard(request: web.Request, handler):
    """Запросы, меняющие данные, — только со страниц этого же сайта (защита от CSRF)."""
    if request.method in UNSAFE_METHODS:
        origin = request.headers.get("Origin")
        if origin is not None:
            if origin == "null" or urlsplit(origin).netloc.lower() != request.host.lower():
                log.warning("Чужой Origin %r для %s %s от %s", origin[:100], request.method, request.path,
                            client_ip(request))
                return error_response(403, "Запрос с чужого сайта отклонён", "bad_origin")
        elif request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return error_response(403, "Запрос с чужого сайта отклонён", "bad_origin")
    return await handler(request)
