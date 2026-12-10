"""Подключение к базе данных: PostgreSQL (основной режим, поднимается в Docker) или файл SQLite.

    DATABASE_URL=postgresql://flowercheck:пароль@localhost:5433/flowercheck   → PostgreSQL
    без DATABASE_URL                                                         → SQLite-файл (тесты, демо, офлайн)

Хранилища (storage.py, users.py) пишут SQL один раз: плейсхолдеры «?», конструкции, общие для обеих СУБД.
Этот модуль подставляет плейсхолдеры нужной базы (%s у PostgreSQL), приводит типы (даты, JSON, логические),
ведёт транзакции и восстанавливает оборванное соединение с PostgreSQL.

Значения всегда передаются отдельно от текста SQL — склеить запрос со строкой пользователя здесь нельзя.
"""

import json
import logging
import sqlite3
import threading
import weakref
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

log = logging.getLogger("flowercheck.db")

try:  # драйвер PostgreSQL нужен только в режиме PostgreSQL
    import psycopg
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover
    psycopg = None

_open: "weakref.WeakSet[Database]" = weakref.WeakSet()


def is_postgres_url(target) -> bool:
    return isinstance(target, str) and target.startswith(("postgresql://", "postgres://"))


class Database:
    """Одно соединение на хранилище; доступ из рабочих потоков бота — под замком."""

    def __init__(self, target: "str | Path"):
        self.postgres = is_postgres_url(target)
        self.target = target if self.postgres else Path(target)
        self._lock = threading.RLock()
        if self.postgres:
            if psycopg is None:
                raise RuntimeError("Для PostgreSQL установите драйвер: pip install \"psycopg[binary]\"")
            self.IntegrityError = psycopg.IntegrityError
        else:
            self.target.parent.mkdir(parents=True, exist_ok=True)
            self.IntegrityError = sqlite3.IntegrityError
        self._conn = self._connect()
        _open.add(self)

    def __repr__(self):
        return f"<Database {'postgres' if self.postgres else self.target}>"

    # --- соединение ----------------------------------------------------------------------

    def _connect(self):
        if self.postgres:
            return psycopg.connect(self.target, connect_timeout=10, application_name="flowercheck")
        # бот обращается к базе из рабочих потоков (asyncio.to_thread) — соединение общее, доступ под замком
        conn = sqlite3.connect(self.target, check_same_thread=False, timeout=10)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _ensure_connected(self):
        """PostgreSQL перезапустили или сеть моргнула — переподключаемся перед следующей операцией."""
        if self.postgres and (self._conn.closed or self._conn.broken):
            log.warning("Соединение с PostgreSQL потеряно — переподключаюсь")
            self._conn = self._connect()

    def close(self):
        with self._lock:
            if not (self.postgres and self._conn.closed):
                self._conn.close()

    # --- запросы -------------------------------------------------------------------------

    def _sql(self, sql: str) -> str:
        # у psycopg «%» — служебный символ, поэтому сначала его экранируем, потом меняем «?» на «%s»
        return sql.replace("%", "%%").replace("?", "%s") if self.postgres else sql

    def _params(self, params) -> tuple:
        if self.postgres:
            return tuple(params)
        return tuple(_to_sqlite(v) for v in params)

    @contextmanager
    def transaction(self):
        """Все запросы внутри — одна транзакция: при ошибке откатывается целиком."""
        with self._lock:
            self._ensure_connected()
            try:
                yield self
                self._conn.commit()
            except BaseException:
                try:
                    self._conn.rollback()
                except Exception:  # соединение уже оборвано — откатывать нечего
                    pass
                raise

    def execute(self, sql: str, params=()):
        """Запрос внутри transaction(). Возвращает курсор (fetchone / fetchall / rowcount)."""
        cur = self._conn.cursor()
        cur.execute(self._sql(sql), self._params(params))
        return cur

    def insert(self, sql: str, params=()) -> int:
        """INSERT … → id новой строки (RETURNING у PostgreSQL, lastrowid у SQLite)."""
        if self.postgres:
            return self.execute(sql + " RETURNING id", params).fetchone()[0]
        return self.execute(sql, params).lastrowid

    def fetchone(self, sql: str, params=()):
        with self.transaction():
            return self.execute(sql, params).fetchone()

    def fetchall(self, sql: str, params=()) -> list:
        with self.transaction():
            return self.execute(sql, params).fetchall()

    def script(self, sql: str):
        """Несколько команд через «;» (схема таблиц)."""
        with self.transaction():
            for statement in (s.strip() for s in sql.split(";")):
                if statement:
                    self.execute(statement)

    def columns(self, table: str) -> set[str]:
        if self.postgres:
            rows = self.fetchall("SELECT column_name FROM information_schema.columns "
                                 "WHERE table_schema = current_schema() AND table_name = ?", (table,))
            return {r[0] for r in rows}
        if not table.isidentifier():  # имя таблицы подставляется в PRAGMA — только из кода
            raise ValueError(table)
        return {r[1] for r in self.fetchall(f"PRAGMA table_info({table})")}

    # --- типы ----------------------------------------------------------------------------

    def json(self, value):
        """Значение для колонки JSON: JSONB у PostgreSQL, текст у SQLite."""
        return Jsonb(value) if self.postgres else json.dumps(value, ensure_ascii=False)

    @property
    def for_update(self) -> str:
        """Блокировка строки до конца транзакции (в SQLite пишет всегда один процесс за раз)."""
        return " FOR UPDATE" if self.postgres else ""

    def is_unique_violation(self, error: Exception) -> bool:
        if self.postgres:
            return isinstance(error, psycopg.errors.UniqueViolation)
        return isinstance(error, sqlite3.IntegrityError) and "UNIQUE" in str(error)


def _to_sqlite(value):
    """В SQLite даты хранятся текстом ISO 8601 — так они сортируются и сравниваются правильно."""
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    return value


def as_datetime(value) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def as_json(value):
    return json.loads(value) if isinstance(value, (str, bytes)) else value


def close_matching(fragment: str):
    """Закрыть соединения, чей адрес содержит fragment (тесты убирают за собой временные схемы)."""
    for db in list(_open):
        if fragment in str(db.target):
            db.close()
