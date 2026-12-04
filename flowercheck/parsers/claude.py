"""Разбор заказа языковой моделью Claude (Anthropic API) со строгим JSON-выводом."""

import json
from datetime import date

import anthropic

from ..catalog import Catalog
from ..models import ParsedOrder


class ParseError(Exception):
    pass


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "customer_name": _nullable({"type": "string"}),
        "customer_phone": _nullable({"type": "string"}),
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sku": _nullable({"type": "string"}),
                    "spoken_name": {"type": "string"},
                    "quantity": {"type": "integer"},
                },
                "required": ["sku", "spoken_name", "quantity"],
                "additionalProperties": False,
            },
        },
        "delivery_address": _nullable({"type": "string"}),
        "delivery_time": _nullable({"type": "string"}),
        "recipient_name": _nullable({"type": "string"}),
        "recipient_phone": _nullable({"type": "string"}),
        "card_text": _nullable({"type": "string"}),
        "comment": _nullable({"type": "string"}),
    },
    "required": [
        "customer_name", "customer_phone", "items", "delivery_address", "delivery_time",
        "recipient_name", "recipient_phone", "card_text", "comment",
    ],
    "additionalProperties": False,
}

SYSTEM_TEMPLATE = """Ты разбираешь заказы, которые флорист цветочного магазина надиктовал голосом, \
и превращаешь их в структурированный заказ. Текст получен распознаванием речи и может содержать ошибки.

Прайс магазина:
{catalog}

Правила:
- Для каждой позиции укажи sku из прайса. Если такого товара в прайсе нет, поставь sku = null, \
а в spoken_name запиши, как его назвали.
- Цены не указывай: система посчитает их по прайсу сама.
- quantity — целое число; если количество не названо, ставь 1. Числа словами переводи в цифры.
- Доставку в items не добавляй: если назван адрес, система добавит её сама. \
Открытку добавляй в items, только если её заказали без текста.
- delivery_time пиши в формате «ДД.ММ, ЧЧ:ММ», считая от сегодняшней даты. Время без уточнения \
(«к шести») в цветочном магазине почти всегда вечернее, то есть 18:00. Если назван только день — «ДД.ММ».
- card_text — текст открытки дословно, с заглавной буквы и с нормальной пунктуацией.
- Имена пиши в именительном падеже («счёт для Анны» → «Анна»), адреса — как принято в адресах \
(«ул. Ленина, д. 5, кв. 12»).
- recipient_* — получатель букета, если он отличается от заказчика.
- comment — пожелания к букету, которые не относятся к позициям («в пастельных тонах», «без лилий»).
- Ничего не выдумывай: если чего-то не прозвучало, ставь null.
- Ошибки распознавания исправляй по смыслу, опираясь на прайс."""


class ClaudeParser:
    name = "Claude (Anthropic API)"

    def __init__(self, catalog: Catalog, model: str, api_key: str | None = None):
        self.catalog = catalog
        self.model = model
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.system = SYSTEM_TEMPLATE.format(catalog=catalog.prompt_table())

    def _ask(self, user_content: str) -> ParsedOrder:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=8000,
            system=self.system,
            messages=[{"role": "user", "content": user_content}],
            # Задача простая, а флорист ждёт ответа: низкий уровень рассуждений = быстрее и дешевле
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": ORDER_SCHEMA},
            },
            # Если основная модель откажется отвечать, API автоматически повторит запрос на запасной
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise ParseError("Модель отказалась обработать запрос")
        if response.stop_reason == "max_tokens":
            raise ParseError("Ответ модели оборвался — заказ слишком длинный")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if not text:
            raise ParseError("Модель не вернула заказ")
        return ParsedOrder.model_validate_json(text)

    def parse(self, text: str, today: date) -> ParsedOrder:
        return self._ask(f"Сегодня {today:%d.%m.%Y}.\n\nНадиктованный заказ:\n«{text}»")

    def apply_correction(self, order: ParsedOrder, text: str, today: date) -> ParsedOrder:
        current = json.dumps(order.model_dump(), ensure_ascii=False, indent=2)
        return self._ask(
            f"Сегодня {today:%d.%m.%Y}.\n\nТекущий заказ (JSON):\n{current}\n\n"
            f"Флорист внёс правку:\n«{text}»\n\n"
            "Примени правку и верни полный обновлённый заказ. Всё, чего правка не касается, оставь как было."
        )
