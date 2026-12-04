"""Метрики качества: сравнение результата с эталонной разметкой."""

import re

from flowercheck.catalog import Catalog, normalize
from flowercheck.models import Invoice
from flowercheck.parsers.rules import NUMBER_WORDS, _can_join

FIELDS = ("customer_name", "customer_phone", "delivery_address", "delivery_time", "card_text")


# --- позиции заказа --------------------------------------------------------------

def invoice_lines(invoice: Invoice) -> tuple[dict[str, int], int]:
    """Позиции счёта: {sku: количество} и число позиций «нет в прайсе»."""
    known = {l.sku: l.quantity for l in invoice.lines if l.known}
    unknown = sum(1 for l in invoice.lines if not l.known)
    return known, unknown


def item_counts(pred: dict[str, int], gold: dict[str, int]) -> tuple[int, int, int]:
    """TP — позиция и количество совпали; FP — лишняя или с неверным количеством; FN — пропущенная."""
    tp = sum(1 for sku, q in pred.items() if gold.get(sku) == q)
    return tp, len(pred) - tp, len(gold) - tp


def gold_total(case: dict, catalog: Catalog) -> int:
    return sum(catalog.get(sku).price * q for sku, q in case["lines"].items())


# --- поля заказа ----------------------------------------------------------------

def _phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits[0] == "7":
        digits = "8" + digits[1:]
    return digits


def _address_ok(pred: str | None, keys: list[str] | None) -> bool:
    """Адрес верен, если в нём есть улица и ровно те же номера дома/квартиры.

    Форматы бывают разные («Ленина 5, квартира 12» и «ул. Ленина, д. 5, кв. 12»), поэтому
    сравниваем не строку целиком, а ключевые части.
    """
    if keys is None or pred is None:
        return keys is None and pred is None
    words = normalize(pred).split()
    gold_digits = sorted(k for k in keys if k.isdigit())
    pred_digits = sorted(w for w in words if w.isdigit())
    streets = [k for k in keys if not k.isdigit()]
    return pred_digits == gold_digits and all(any(w.startswith(s) for w in words) for s in streets)


def field_ok(field: str, pred, case: dict) -> bool:
    if field == "delivery_address":
        return _address_ok(pred, case.get("address"))
    gold = case.get(field)
    if field == "customer_phone":
        return _phone(pred) == _phone(gold)
    if gold is None or pred is None:
        return gold is None and pred is None
    return normalize(pred) == normalize(gold)


# --- распознавание речи -------------------------------------------------------------

def _words_with_numbers(text: str) -> list[str]:
    """Слова текста, где числительные заменены цифрами: «двадцать пять» и «25» считаем одинаково."""
    out: list[str] = []
    current: int | None = None
    for token in normalize(text).split():
        value = int(token) if token.isdigit() else NUMBER_WORDS.get(token)
        if value is not None and not token.isdigit() and current is not None and _can_join(current, value):
            current += value
            continue
        if current is not None:
            out.append(str(current))
            current = None
        if value is not None and not token.isdigit():
            current = value
        else:
            out.append(token)
    if current is not None:
        out.append(str(current))
    return out


def wer(reference: str, hypothesis: str) -> tuple[int, int]:
    """Word Error Rate: (число ошибок — замены+вставки+удаления, число слов эталона)."""
    ref, hyp = _words_with_numbers(reference), _words_with_numbers(hypothesis)
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1], len(ref)
