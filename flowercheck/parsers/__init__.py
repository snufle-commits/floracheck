"""Разборщики надиктованных заказов: Claude (онлайн) и правила (офлайн)."""

import logging
from datetime import date
from typing import Protocol

from ..catalog import Catalog
from ..config import Config
from ..models import ParsedOrder

log = logging.getLogger("flowercheck")


class OrderParser(Protocol):
    name: str

    def parse(self, text: str, today: date) -> ParsedOrder: ...

    def apply_correction(self, order: ParsedOrder, text: str, today: date) -> ParsedOrder: ...


class FallbackParser:
    """Основной разборщик с запасным.

    Если Claude недоступен (нет интернета, лимит запросов, сбой API, отказ модели),
    заказ разбирается офлайн-правилами — флорист всё равно получает черновик.
    """

    def __init__(self, primary: OrderParser, backup: OrderParser):
        self.primary = primary
        self.backup = backup
        self.name = f"{primary.name}, запасной — {backup.name}"

    def _call(self, method: str, *args) -> ParsedOrder:
        try:
            return getattr(self.primary, method)(*args)
        except Exception as e:
            log.warning("%s не сработал (%s: %s), разбираю запасным способом",
                        self.primary.name, type(e).__name__, e)
            return getattr(self.backup, method)(*args)

    def parse(self, text: str, today: date) -> ParsedOrder:
        return self._call("parse", text, today)

    def apply_correction(self, order: ParsedOrder, text: str, today: date) -> ParsedOrder:
        return self._call("apply_correction", order, text, today)


def make_parser(config: Config, catalog: Catalog, kind: str | None = None) -> OrderParser:
    from .rules import RulesParser

    kind = kind or config.parser_kind
    if kind == "claude":
        from .claude import ClaudeParser

        claude = ClaudeParser(catalog, model=config.claude_model, api_key=config.anthropic_key)
        return FallbackParser(claude, RulesParser(catalog))
    if kind == "claude-only":  # без запасного — для честного замера качества модели
        from .claude import ClaudeParser

        return ClaudeParser(catalog, model=config.claude_model, api_key=config.anthropic_key)
    if kind == "rules":
        return RulesParser(catalog)
    raise ValueError(f"Неизвестный разборщик: {kind}")
