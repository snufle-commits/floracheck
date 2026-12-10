"""Общая логика приложения, которой пользуются и Telegram-бот, и консольная утилита.

Конвейер: голос → текст (Whisper) → заказ (Claude или правила) → счёт (прайс) → PDF + SQLite.
Время каждого этапа пишется в лог — по нему видно, где узкое место.
"""

import json
import logging
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from .catalog import Catalog
from .config import Config, load_config
from .invoice_pdf import render_invoice, set_currency
from .models import Invoice, ParsedOrder
from .parsers import make_parser
from .pricing import build_invoice
from .storage import OrderStore
from .stt import transcribe

log = logging.getLogger("flowercheck")


@contextmanager
def timed(stage: str):
    start = time.perf_counter()
    try:
        yield
    finally:
        log.info("⏱ %s: %.2f с", stage, time.perf_counter() - start)


def load_shop(path: Path) -> dict:
    """Настройки магазина из shop.json. Валюта применяется ко всем суммам бота, счёта и панели."""
    shop = json.loads(Path(path).read_text(encoding="utf-8"))
    shop["_base_dir"] = str(Path(path).resolve().parent)  # от этой папки ищется картинка Kaspi QR
    set_currency(shop.get("currency", "₸"))
    return shop


class FlowerCheck:
    def __init__(self, config: Config | None = None, parser_kind: str | None = None):
        self.config = config or load_config()
        self.catalog = Catalog.load(self.config.price_list)
        self.shop = load_shop(self.config.shop_file)
        self.parser = make_parser(self.config, self.catalog, parser_kind)
        self.store = OrderStore(self.config.database_url or self.config.db_path)

    def speech_to_text(self, audio_path: Path) -> str:
        with timed("распознавание речи"):
            return transcribe(
                audio_path,
                model_size=self.config.whisper_model,
                device=self.config.whisper_device,
                vocabulary_hint=self.catalog.vocabulary_hint(),
            )

    def draft(self, text: str) -> Invoice:
        with timed("разбор заказа"):
            order = self.parser.parse(text, date.today())
        return build_invoice(order, self.catalog)

    def correct(self, order: ParsedOrder, text: str) -> Invoice:
        with timed("правка заказа"):
            new_order = self.parser.apply_correction(order, text, date.today())
        return build_invoice(new_order, self.catalog)

    def finalize(self, invoice: Invoice, chat_id: int | None = None, transcript: str | None = None,
                 created_by: str | None = None) -> Path:
        """Сохраняет заказ (статус «Новый»), присваивает номер и формирует PDF-счёт."""
        with timed("счёт: сохранение и PDF"):
            number = self.store.save(invoice, chat_id=chat_id, transcript=transcript, created_by=created_by)
            path = self.config.out_dir / f"schet_{number:05d}.pdf"
            return render_invoice(invoice, self.shop, path)
