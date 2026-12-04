"""Офлайн-разборщик заказов на правилах и нечётком поиске.

Работает без интернета и API-ключей — для демо и как запасной вариант.
Понимает типовые фразы флориста, но хуже, чем языковая модель, справляется
со свободной речью.
"""

import re
from datetime import date, timedelta

from ..catalog import Catalog, normalize
from ..models import ParsedItem, ParsedOrder

UNITS = {
    "ноль": 0, "один": 1, "одна": 1, "одну": 1, "одной": 1, "часу": 1,
    "два": 2, "две": 2, "двух": 2, "три": 3, "трех": 3, "четыре": 4, "четырех": 4,
    "пять": 5, "пяти": 5, "шесть": 6, "шести": 6, "семь": 7, "семи": 7,
    "восемь": 8, "восьми": 8, "девять": 9, "девяти": 9,
}
TEENS = {
    "десять": 10, "десяти": 10, "одиннадцать": 11, "одиннадцати": 11,
    "двенадцать": 12, "двенадцати": 12, "тринадцать": 13, "четырнадцать": 14,
    "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18,
    "девятнадцать": 19,
}
TENS = {
    "двадцать": 20, "двадцати": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
    "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80, "девяносто": 90,
}
HUNDREDS = {"сто": 100, "двести": 200, "триста": 300, "пятьсот": 500}
NUMBER_WORDS = {**UNITS, **TEENS, **TENS, **HUNDREDS}

HOUR_WORDS = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))

FILLER = {
    "и", "а", "не", "но", "на", "с", "со", "в", "к", "для", "еще", "ещё", "плюс",
    "добавь", "добавить", "добавим", "поставь", "положи", "сделай", "нужно", "надо",
    "давай", "возьми", "пожалуйста", "штук", "штуки", "штука", "шт", "веток", "ветки",
    "ветка", "ветку", "веточки", "так", "вот", "значит", "ну", "там", "лучше", "заменить",
    "замени", "поменяй", "вместо", "итого", "всего", "букет", "букета", "букете", "из",
    "сч", "счет", "заказ",
}
REMOVE_WORDS = ("убери", "убрать", "удали", "удалить", "без ", "не надо", "не нужно", "не нужна", "не нужен")

DAY_OFFSETS = {"сегодня": 0, "завтра": 1, "послезавтра": 2}


# --- числа -----------------------------------------------------------------

def _can_join(current: int, value: int) -> bool:
    if current >= 100 and current % 100 == 0 and value < 100:
        return True
    return current % 100 >= 20 and current % 10 == 0 and value < 10


def extract_numbers(text: str) -> tuple[list[int], str]:
    """Возвращает числа из текста (цифрами и словами) и текст без них."""
    numbers: list[int] = []
    rest: list[str] = []
    current: int | None = None

    def flush():
        nonlocal current
        if current is not None:
            numbers.append(current)
            current = None

    for token in normalize(text).split():
        if token.isdigit():
            flush()
            numbers.append(int(token))
        elif token in NUMBER_WORDS:
            value = NUMBER_WORDS[token]
            if current is not None and _can_join(current, value):
                current += value
            else:
                flush()
                current = value
        else:
            flush()
            rest.append(token)
    flush()
    return numbers, " ".join(rest)


def _word_to_int(token: str) -> int | None:
    token = normalize(token)
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


# --- отдельные поля заказа ----------------------------------------------------

CARD_QUOTED = re.compile(
    r"открыт\w*\s*(?:с\s+(?:текстом|надписью)|текст)?\s*[:\-—,]?\s*[«\"“„](?P<text>.+?)[»\"”“]", re.I)
CARD_TAIL = re.compile(
    r"открыт\w*\s*(?:(?:с\s+(?:текстом|надписью)|текст)\s*[:\-—]?|[:\-—])\s*(?P<text>[^.;!?]+[!?]?)", re.I)
PHONE = re.compile(r"(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
TIME = re.compile(
    rf"(?:(?P<day1>сегодня|завтра|послезавтра)\s*,?\s*)?"
    # (?<!\w) — предлог отдельным словом: иначе «Пушки|на 10» и «шту|к двадцать» читались как время
    rf"(?<!\w)(?P<prep>к|до|в|на)\s+(?P<h>\d{{1,2}}|{HOUR_WORDS})(?:[:.](?P<m>\d{{2}}))?"
    rf"(?:\s+час\w*)?(?:\s+(?P<part>утра|дня|вечера|ночи))?"
    rf"(?:\s*,?\s*(?P<day2>сегодня|завтра|послезавтра))?",
    re.I,
)
DAY_ONLY = re.compile(r"\b(сегодня|завтра|послезавтра)\b", re.I)
ADDRESS = re.compile(
    r"(?:доставк\w*|доставить|отвезти|привезти)\s*(?:на\s+адрес|по\s+адресу|на|в|:)?\s*(?P<addr>[^.;]+)",
    re.I)
ADDRESS_ONLY = re.compile(r"адрес\w*\s*[:\-—]?\s*(?P<addr>[^.;]+)", re.I)
CUSTOMER = re.compile(
    r"(?:(?:сч[её]т|заказ)\s+(?:для|на)|^\s*для|клиент\w*\s*[:\-—]?)\s+(?P<name>[А-ЯЁа-яё\-]+)", re.I)


def _to_nominative(name: str) -> str:
    """Грубо переводит имя из родительного падежа: «Анны» → «Анна», «Ивана» → «Иван»."""
    n = name.strip().capitalize()
    low = n.lower()
    if low.endswith("ии"):
        return n[:-1] + "я"
    if low.endswith("ьи"):
        return n[:-1] + "я"
    if low.endswith(("ия", "ея")):  # «Василия» → «Василий», «Сергея» → «Сергей»
        return n[:-1] + "й"
    if low.endswith("ы"):
        return n[:-1] + "а"
    if low.endswith("и") and len(low) > 2 and low[-2] in "кгхжшчщ":
        return n[:-1] + "а"
    if low.endswith("а") and len(low) > 3 and low[-2] not in "аеёиоуыэюя":
        return n[:-1]
    return n


def _cut(text: str, match: re.Match) -> str:
    return text[: match.start()] + " , " + text[match.end():]


def _parse_time(match: re.Match, today: date) -> str | None:
    hour = _word_to_int(match.group("h"))
    if hour is None or hour > 23:
        return None
    minutes = int(match.group("m")) if match.group("m") else 0
    part = (match.group("part") or "").lower()
    if part in ("дня", "вечера") and hour < 12:
        hour += 12
    elif not part and hour < 8:  # «к шести» во флористике — это 18:00, а не 6 утра
        hour += 12
    day_word = (match.group("day1") or match.group("day2") or "").lower()
    day = today + timedelta(days=DAY_OFFSETS.get(day_word, 0))
    return f"{day:%d.%m}, {hour:02d}:{minutes:02d}"


def _time_is_plausible(match: re.Match) -> bool:
    prep = match.group("prep").lower()
    if prep in ("к", "до"):
        return True
    # «в 5» и «на 5» без уточнения слишком похожи на номер дома
    return bool(match.group("m") or match.group("part") or match.group("day1") or match.group("day2"))


def _clean_address(addr: str) -> str:
    addr = re.sub(r"\s+", " ", addr).strip(" ,—-")
    addr = re.sub(r"\s*,\s*,+", ",", addr)
    addr = re.sub(r"(?:,|\s)+(?:и|а)$", "", addr).strip(" ,")
    return addr[:1].upper() + addr[1:] if addr else addr


# --- основной разбор ------------------------------------------------------------

def _parse_fields(text: str, today: date) -> tuple[ParsedOrder, str]:
    """Достаёт из текста открытку, телефон, время, адрес и клиента; возвращает остаток."""
    order = ParsedOrder()

    m = CARD_QUOTED.search(text) or CARD_TAIL.search(text)
    if m:
        card = m.group("text").strip().strip(",")
        order.card_text = card[:1].upper() + card[1:]
        text = text[: m.start()] + " открытка , " + text[m.end():]

    m = PHONE.search(text)
    if m:
        order.customer_phone = re.sub(r"[^\d+]", "", m.group(0))
        text = _cut(text, m)

    for m in TIME.finditer(text):
        if _time_is_plausible(m):
            order.delivery_time = _parse_time(m, today)
            text = _cut(text, m)
            break
    m = DAY_ONLY.search(text)
    if m:
        if not order.delivery_time:
            day = today + timedelta(days=DAY_OFFSETS[m.group(1).lower()])
            order.delivery_time = f"{day:%d.%m}"
        text = _cut(text, m)

    m = ADDRESS.search(text) or ADDRESS_ONLY.search(text)
    if m:
        addr = _clean_address(m.group("addr"))
        if addr:
            order.delivery_address = addr
        text = _cut(text, m)

    m = CUSTOMER.search(text)
    if m:
        order.customer_name = _to_nominative(m.group("name"))
        text = _cut(text, m)

    return order, text


def _parse_items(text: str, catalog: Catalog, prefer_skus: set[str] | None = None) -> list[ParsedItem]:
    items: list[ParsedItem] = []
    # «пять гипсофил в коробку» — упаковку отделяем в отдельную позицию
    text = re.sub(r"\s+(?:в|во)\s+(?=короб|крафт|пл[её]нк|бумаг)", " , ", text, flags=re.I)
    chunks = re.split(r"[,;.\n]|\s+и\s+|\s+плюс\s+|\s+ещ[её]\s+", text, flags=re.I)
    for chunk in chunks:
        low = normalize(chunk)
        if not low or "доставк" in low:
            continue
        removing = any(w in low + " " for w in REMOVE_WORDS)
        numbers, rest = extract_numbers(low)
        words = [w for w in rest.split() if w not in FILLER and not w.startswith(("убер", "удал"))]
        name = " ".join(words)
        if not name:
            continue

        product = None
        if prefer_skus:  # в правках сначала ищем среди того, что уже есть в заказе
            product, _ = catalog.match(name, only_skus=prefer_skus)
        if product is None:
            product, _ = catalog.match(name)

        quantity = 0 if removing else (numbers[-1] if numbers else 1)
        if product is not None:
            items.append(ParsedItem(sku=product.sku, spoken_name=name, quantity=quantity))
        elif numbers and not removing:
            # Количество названо, а товара нет в прайсе — покажем флористу как «уточнить»
            items.append(ParsedItem(sku=None, spoken_name=name, quantity=quantity))
    return items


# --- исправление типовых ошибок распознавания речи ---------------------------------
# Найдены оценкой на озвученном наборе (evaluation/): Whisper склеивает соседние слова
# и иногда теряет первую букву. Языковая модель исправляет такое по смыслу, правилам нужна помощь.

GLUED_NUMBERS = {  # начало склеенного слова → числительное: «семпионов» = «семь пионов»
    "четыре": "четыре", "восемь": "восемь", "девять": "девять", "десять": "десять",
    "шесть": "шесть", "семь": "семь", "пять": "пять", "три": "три", "два": "два", "две": "две",
    "шес": "шесть", "сем": "семь", "пят": "пять", "тре": "три",
}


def _split_glued(word: str, catalog: Catalog) -> str:
    low = word.lower()
    if low in NUMBER_WORDS or len(low) < 7:
        return word
    _, whole_score = catalog.match(low)
    for prefix in sorted(GLUED_NUMBERS, key=len, reverse=True):
        rest = low[len(prefix):]
        if low.startswith(prefix) and len(rest) >= 4:
            product, score = catalog.match(rest)
            if product is not None and score > whole_score + 5:
                return f"{GLUED_NUMBERS[prefix]} {rest}"
    return word


def _minutes(m: re.Match) -> str:
    return f"{m.group(1)}:{int(m.group(2)):02d}"


def fix_transcript(text: str, catalog: Catalog) -> str:
    text = re.sub(r"(?<!\w)(после)?завтрак(?=\s+(?:\d|" + HOUR_WORDS + r"))", r"\1завтра к", text, flags=re.I)
    text = re.sub(r"(?<!\w)ч[её]т(?=\s+(?:для|на)\b)", "счёт", text, flags=re.I)  # «Чёт для Марии»
    text = re.sub(r"\b(\d{1,2})\s+час\w*\s+(\d{1,2})\s+минут\w*", _minutes, text, flags=re.I)  # «19 часов 30 минут»
    return re.sub(r"[А-Яа-яЁё]+", lambda m: _split_glued(m.group(0), catalog), text)


class RulesParser:
    name = "правила (офлайн)"

    def __init__(self, catalog: Catalog):
        self.catalog = catalog

    def parse(self, text: str, today: date) -> ParsedOrder:
        text = fix_transcript(text, self.catalog)
        order, rest = _parse_fields(text, today)
        order.items = [i for i in _parse_items(rest, self.catalog) if i.quantity > 0]
        return order

    def apply_correction(self, order: ParsedOrder, text: str, today: date) -> ParsedOrder:
        text = fix_transcript(text, self.catalog)
        patch, rest = _parse_fields(text, today)
        current = {i.sku for i in order.items if i.sku}
        changes = _parse_items(rest, self.catalog, prefer_skus=current)

        new = order.model_copy(deep=True)
        for field in ("customer_name", "customer_phone", "delivery_address", "delivery_time", "card_text"):
            value = getattr(patch, field)
            if value:
                setattr(new, field, value)

        for change in changes:
            existing = next((i for i in new.items if change.sku and i.sku == change.sku), None)
            if existing:
                existing.quantity = change.quantity
            elif change.quantity > 0:
                new.items.append(change)
        new.items = [i for i in new.items if i.quantity > 0]
        return new
