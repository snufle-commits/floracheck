"""Модели данных: что ИИ извлёк из речи и итоговый счёт."""

from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel


class ParsedItem(BaseModel):
    """Одна позиция, как её понял разборщик. Цены здесь нет — её берём из прайса."""

    sku: str | None = None  # код товара из прайса; None — товара нет в прайсе
    spoken_name: str  # как позицию назвал флорист
    quantity: int = 1  # 0 — «убрать позицию» (используется в правках)


class ParsedOrder(BaseModel):
    """Заказ, извлечённый из надиктованного текста."""

    customer_name: str | None = None
    customer_phone: str | None = None
    items: list[ParsedItem] = []
    delivery_address: str | None = None
    delivery_time: str | None = None  # «ДД.ММ, ЧЧ:ММ»
    recipient_name: str | None = None
    recipient_phone: str | None = None
    card_text: str | None = None
    comment: str | None = None


@dataclass
class InvoiceLine:
    sku: str | None
    name: str
    unit: str
    quantity: int
    price: int  # рублей за единицу
    known: bool = True  # False — позиции нет в прайсе, цену нужно уточнить

    @property
    def amount(self) -> int:
        return self.price * self.quantity


@dataclass
class Invoice:
    order: ParsedOrder
    lines: list[InvoiceLine]
    number: int | None = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.lines)

    @property
    def has_unknown(self) -> bool:
        return any(not line.known for line in self.lines)
