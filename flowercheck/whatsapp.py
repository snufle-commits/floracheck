"""Отправка счёта клиенту в WhatsApp через ссылку wa.me.

Ссылка открывает чат с клиентом с уже набранным текстом: флористу остаётся
приложить PDF и нажать «Отправить». Это работает с обычным WhatsApp магазина,
без регистрации в Meta и без риска блокировки номера. Файл через wa.me передать
нельзя — для полностью автоматической отправки нужен WhatsApp Business Platform.
"""

import re
from urllib.parse import quote

MAX_URL = 1800  # длинные ссылки Telegram может не принять в кнопке


def normalize_phone(phone: str | None) -> str | None:
    """Номер в международном формате без «+»: «8 701 123-45-67» → «77011234567».

    Без кода страны считаем номер казахстанским (+7). None — если номер не похож на телефон."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 10 and digits[0] in "67":  # «701 123 45 67» — без кода страны
        digits = "7" + digits
    elif len(digits) == 11 and digits[0] == "8":  # «8 701 …» — как набирают в Казахстане и России
        digits = "7" + digits[1:]
    if len(digits) == 11 and digits[0] == "7":
        return digits
    if phone.strip().startswith("+") and 10 <= len(digits) <= 15:  # другие страны
        return digits
    return None


def wa_link(phone: str | None, text: str) -> str:
    """Ссылка на чат WhatsApp с готовым текстом. Без номера WhatsApp предложит выбрать контакт."""
    number = normalize_phone(phone) or ""
    return f"https://wa.me/{number}?text={quote(text, safe='')}"


def fits(url: str) -> bool:
    return len(url) <= MAX_URL
