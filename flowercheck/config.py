"""Настройки приложения. Берутся из переменных окружения или файла .env."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Config:
    telegram_token: str | None
    anthropic_key: str | None
    parser: str  # auto | claude | rules
    claude_model: str
    whisper_model: str
    whisper_device: str
    price_list: Path
    shop_file: Path
    db_path: Path  # файл SQLite — если DATABASE_URL не задан
    out_dir: Path
    manager_ids: frozenset[int] = frozenset()  # пусто — менеджеры все (удобно для демо)
    staff_ids: frozenset[int] = frozenset()  # пусто — ботом может пользоваться любой
    shop_chat_id: int | None = None  # общий чат магазина для новых заказов и статусов
    web_host: str = "127.0.0.1"  # веб-панель аналитики; 0.0.0.0 — доступ из локальной сети
    web_port: int = 8080  # 0 — не запускать панель вместе с ботом
    database_url: str | None = None  # postgresql://… — заказы и сотрудники в PostgreSQL (Docker)
    users_db: Path = ROOT / "data" / "users.db"  # сотрудники панели в SQLite (без DATABASE_URL)
    jwt_secret: str | None = None  # ключ подписи JWT; пусто — создаётся случайный в data/.jwt_secret
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 7
    cookie_secure: str = "auto"  # auto — флаг Secure при HTTPS; 1 — всегда (панель за HTTPS-прокси)
    ollama_url: str = "http://127.0.0.1:11434"  # локальная Ollama для ИИ-анализа продаж
    qwen_model: str = "qwen3-vl:8b-instruct"
    local_networks: tuple[str, ...] = ()  # сети, которые считаются «этим компьютером» (шлюз Docker)

    def is_manager(self, user_id: int) -> bool:
        return not self.manager_ids or user_id in self.manager_ids

    def is_staff(self, user_id: int) -> bool:
        return not self.staff_ids or user_id in self.staff_ids or user_id in self.manager_ids

    @property
    def parser_kind(self) -> str:
        """Какой разборщик заказов реально использовать."""
        if self.parser == "auto":
            return "claude" if self.anthropic_key else "rules"
        return self.parser


def load_config() -> Config:
    return Config(
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        anthropic_key=os.getenv("ANTHROPIC_API_KEY") or None,
        parser=os.getenv("PARSER", "auto").lower(),
        claude_model=os.getenv("CLAUDE_MODEL", "claude-opus-5-5"),
        whisper_model=os.getenv("WHISPER_MODEL", "small"),
        whisper_device=os.getenv("WHISPER_DEVICE", "cpu"),
        price_list=Path(os.getenv("PRICE_LIST", ROOT / "data" / "price_list.csv")),
        shop_file=Path(os.getenv("SHOP_FILE", ROOT / "data" / "shop.json")),
        db_path=Path(os.getenv("DB_PATH", ROOT / "data" / "orders.db")),
        out_dir=Path(os.getenv("OUT_DIR", ROOT / "out")),
        manager_ids=_ids(os.getenv("MANAGER_IDS")),
        staff_ids=_ids(os.getenv("STAFF_IDS")),
        shop_chat_id=int(os.getenv("SHOP_CHAT_ID")) if os.getenv("SHOP_CHAT_ID") else None,
        web_host=os.getenv("WEB_HOST", "127.0.0.1"),
        web_port=int(os.getenv("WEB_PORT", "8080")),
        database_url=os.getenv("DATABASE_URL") or None,
        users_db=Path(os.getenv("USERS_DB", ROOT / "data" / "users.db")),
        jwt_secret=os.getenv("JWT_SECRET") or None,
        jwt_access_minutes=int(os.getenv("JWT_ACCESS_MINUTES", "15")),
        jwt_refresh_days=int(os.getenv("JWT_REFRESH_DAYS", "7")),
        cookie_secure=os.getenv("COOKIE_SECURE", "auto").lower(),
        ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
        qwen_model=os.getenv("QWEN_MODEL", "qwen3-vl:8b-instruct"),
        local_networks=tuple(n.strip() for n in os.getenv("LOCAL_NETWORKS", "").split(",") if n.strip()),
    )


def _ids(value: str | None) -> frozenset[int]:
    """«123, 456» → {123, 456} — Telegram-ID через запятую."""
    return frozenset(int(x) for x in (value or "").replace(" ", "").split(",") if x)
