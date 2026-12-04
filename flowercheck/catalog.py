"""Прайс-лист магазина и сопоставление «как сказали» → «позиция прайса»."""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz

MATCH_THRESHOLD = 80


def normalize(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Product:
    sku: str
    name: str
    unit: str
    price: int
    category: str
    aliases: list[str]


class Catalog:
    def __init__(self, products: list[Product]):
        self.products = products
        self._by_sku = {p.sku: p for p in products}

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        products = [
            Product(
                sku=r["sku"].strip(),
                name=r["name"].strip(),
                unit=r["unit"].strip(),
                price=int(r["price"]),
                category=r["category"].strip(),
                aliases=[a.strip() for a in r["aliases"].split("|") if a.strip()],
            )
            for r in rows
        ]
        return cls(products)

    def get(self, sku: str | None) -> Product | None:
        return self._by_sku.get(sku) if sku else None

    def first_in_category(self, category: str) -> Product | None:
        return next((p for p in self.products if p.category == category), None)

    def match(self, text: str, only_skus: set[str] | None = None) -> tuple[Product | None, float]:
        """Находит позицию прайса по разговорному названию (с учётом опечаток и падежей)."""
        query = normalize(text)
        if len(query) < 3:
            return None, 0.0
        best, best_score = None, 0.0
        for p in self.products:
            if only_skus is not None and p.sku not in only_skus:
                continue
            for alias in [p.name, *p.aliases]:
                a = normalize(alias)
                score = max(fuzz.ratio(query, a), fuzz.token_sort_ratio(query, a))
                # Короткое слово целиком внутри названия («роз» → «розы красные»)
                if len(query) >= 3 and any(w.startswith(query) or query.startswith(w)
                                           for w in a.split() if len(w) >= 3):
                    score = max(score, 85.0)
                if score > best_score:
                    best, best_score = p, score
        if best_score < MATCH_THRESHOLD:
            return None, best_score
        return best, best_score

    def prompt_table(self) -> str:
        """Прайс в текстовом виде для подсказки языковой модели."""
        lines = ["sku | название | единица | как могут назвать"]
        for p in self.products:
            lines.append(f"{p.sku} | {p.name} | {p.unit} | {', '.join(p.aliases)}")
        return "\n".join(lines)

    def vocabulary_hint(self) -> str:
        """Подсказка для распознавания речи: слова, которые часто звучат в заказах."""
        words = ", ".join(p.aliases[0] for p in self.products)
        return f"Заказ в цветочный магазин: {words}. Доставка, открытка, счёт."
