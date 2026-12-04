"""Оплата в счёте: QR-код Kaspi (Казахстан) или QR по ГОСТ Р 56042-2014 (Россия).

Kaspi. У магазина есть свой Kaspi QR — его выдаёт приложение Kaspi Pay. Это статичный
код: клиент сканирует его в приложении Kaspi.kz и сам вводит сумму. Поэтому в счёт
вставляется картинка этого QR (или QR, собранный из платёжной ссылки Kaspi Pay),
а рядом крупно пишется сумма и номер заказа для комментария к платежу.
Код с уже вписанной суммой Kaspi формирует только через свой API для партнёров.

ГОСТ Р 56042-2014. Строка с реквизитами и суммой; её понимают приложения российских банков.
"""

import io
from pathlib import Path

import qrcode
from PIL import Image as PILImage, UnidentifiedImageError

MAX_IMAGE_BYTES = 10 * 1024 * 1024


def payment_kind(payment: dict) -> str:
    """«kaspi» или «gost». Старые настройки без поля type — это российские реквизиты."""
    if payment.get("type"):
        return payment["type"]
    return "gost" if payment.get("corr_account") else "kaspi"


def kaspi_qr(payment: dict, base_dir: Path) -> tuple[bytes, float] | None:
    """PNG с Kaspi QR магазина и отношение высоты к ширине.

    Берётся картинка из qr_image (путь от папки с shop.json), иначе QR из ссылки pay_link.
    None — если ни того ни другого нет: тогда в счёте остаётся перевод по номеру телефона."""
    image = payment.get("qr_image")
    if image:
        path = Path(image)
        if not path.is_absolute():
            path = base_dir / path
        if not path.is_file():
            raise FileNotFoundError(f"Нет файла с Kaspi QR: {path}. Проверьте qr_image в shop.json")
        if path.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError(f"Файл с Kaspi QR больше 10 МБ: {path}")
        try:
            with PILImage.open(path) as img:
                img.load()
                width, height = img.size
                buf = io.BytesIO()
                img.convert("RGB").save(buf, format="PNG")
        except UnidentifiedImageError:
            raise ValueError(f"{path} — не картинка. Нужен PNG или JPG с Kaspi QR") from None
        return buf.getvalue(), height / width
    link = payment.get("pay_link")
    if link:
        if not link.startswith("https://"):
            raise ValueError("pay_link должна начинаться с https:// — скопируйте ссылку из Kaspi Pay")
        return qr_png(link), 1.0
    return None


def payment_payload(payment: dict, amount_rub: int, purpose: str) -> str:
    """Строка QR по ГОСТ Р 56042-2014 (для российских банков)."""
    fields = {
        "Name": payment["recipient"],
        "PersonalAcc": payment["account"],
        "BankName": payment["bank_name"],
        "BIC": payment["bic"],
        "CorrespAcc": payment["corr_account"],
        "PayeeINN": payment.get("inn", ""),
        "Sum": str(amount_rub * 100),  # в копейках
        "Purpose": purpose,
    }
    # ST00012 — кодировка UTF-8; символ «|» внутри значений запрещён стандартом
    return "ST00012|" + "|".join(f"{k}={str(v).replace('|', ' ')}" for k, v in fields.items() if v)


def qr_png(data: str) -> bytes:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()
