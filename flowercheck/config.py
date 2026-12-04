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
    db_path: Path
    out_dir: Path
    manager_ids: frozenset[int] = frozenset()  # пусто — менеджеры все (удобно для демо)
    staff_ids: frozenset[int] = frozenset()  # пусто — ботом может пользоваться любой
    shop_chat_id: int | None = None  # общий чат магазина для новых заказов и статусов
    web_host: str = "127.0.0.1"  # веб-панель аналитики; 0.0.0.0 — доступ из локальной сети
    web_port: int = 8080  # 0 — не запускать панель вместе с ботом
    web_password: str | None = None  # пароль панели (логин любой); обязателен, если панель видна в сети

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
        web_password=os.getenv("WEB_PASSWORD") or None,
    )


def _ids(value: str | None) -> frozenset[int]:
    """«123, 456» → {123, 456} — Telegram-ID через запятую."""
    return frozenset(int(x) for x in (value or "").replace(" ", "").split(",") if x)
