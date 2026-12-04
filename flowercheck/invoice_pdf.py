"""PDF-счёт для клиента с QR-кодом для оплаты (Kaspi QR или QR по ГОСТ — см. payment.py)."""

import io
import threading
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Invoice
from .payment import kaspi_qr, payment_kind, payment_payload, qr_png

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
ACCENT = colors.HexColor("#2F6B4F")
MUTED = colors.HexColor("#6B6B6B")
LINE = colors.HexColor("#DADADA")


_fonts_lock = threading.Lock()
_fonts_ready = False


def _register_fonts():
    # Счета рисуются в рабочих потоках: без замка второй поток мог увидеть
    # уже зарегистрированный «DejaVu», но ещё не «DejaVu-Bold».
    global _fonts_ready
    with _fonts_lock:
        if _fonts_ready:
            return
        pdfmetrics.registerFont(TTFont("DejaVu", str(FONTS_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONTS_DIR / "DejaVuSans-Bold.ttf")))
        # чтобы теги <b> в тексте переключали на жирный шрифт
        registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")
        _fonts_ready = True


UNIT_FORMS = {"ветка": ("ветка", "ветки", "веток"), "услуга": ("услуга", "услуги", "услуг")}


def qty(n: int, unit: str) -> str:
    """«3 ветки», «5 веток» вместо «3 ветка»."""
    forms = UNIT_FORMS.get(unit)
    if not forms:
        return f"{n} {unit}"
    if n % 10 == 1 and n % 100 != 11:
        word = forms[0]
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = forms[1]
    else:
        word = forms[2]
    return f"{n} {word}"


CURRENCY = {"symbol": "₸"}  # меняется из shop.json («currency»): ₸, ₽, $ …


def set_currency(symbol: str) -> None:
    CURRENCY["symbol"] = symbol


def money(value: int) -> str:
    """12500 → «12 500 ₸» (символ валюты — из настроек магазина)."""
    return f"{value:,}".replace(",", " ") + " " + CURRENCY["symbol"]


rub = money  # старое имя — для совместимости


def _styles():
    base = ParagraphStyle("base", fontName="DejaVu", fontSize=10, leading=14)
    return {
        "base": base,
        "muted": ParagraphStyle("muted", parent=base, textColor=MUTED, fontSize=9, leading=12),
        "shop": ParagraphStyle("shop", parent=base, fontName="DejaVu-Bold", fontSize=15, leading=19,
                               textColor=ACCENT),
        "title": ParagraphStyle("title", parent=base, fontName="DejaVu-Bold", fontSize=18, leading=24),
        "h": ParagraphStyle("h", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=15),
        "right": ParagraphStyle("right", parent=base, alignment=TA_RIGHT),
        "total": ParagraphStyle("total", parent=base, fontName="DejaVu-Bold", fontSize=14, leading=18,
                                alignment=TA_RIGHT),
    }


def render_invoice(invoice: Invoice, shop: dict, path: Path) -> Path:
    _register_fonts()
    s = _styles()
    order = invoice.order
    number = invoice.number or 0
    story = []

    story.append(Paragraph(shop["name"], s["shop"]))
    story.append(Paragraph(f'{shop.get("address", "")} · {shop.get("phone", "")}', s["muted"]))
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(f"Счёт № {number} от {invoice.created_at:%d.%m.%Y}", s["title"]))
    story.append(Spacer(1, 3 * mm))

    who = []
    if order.customer_name:
        who.append(f"<b>Заказчик:</b> {order.customer_name}")
    if order.customer_phone:
        who.append(f"<b>Телефон:</b> {order.customer_phone}")
    for row in who:
        story.append(Paragraph(row, s["base"]))
    story.append(Spacer(1, 5 * mm))

    # Таблица позиций
    data = [["№", "Наименование", "Кол-во", "Цена", "Сумма"]]
    for i, line in enumerate(invoice.lines, 1):
        name = line.name if line.known else f"{line.name} (цена уточняется)"
        data.append([
            str(i),
            Paragraph(name, s["base"]),
            qty(line.quantity, line.unit),
            rub(line.price) if line.known else "—",
            rub(line.amount) if line.known else "—",
        ])
    table = Table(data, colWidths=[10 * mm, 88 * mm, 24 * mm, 24 * mm, 26 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "DejaVu", 10),
        ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("LINEBELOW", (0, 0), (-1, 0), 1, ACCENT),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f"Итого к оплате: {rub(invoice.total)}", s["total"]))
    story.append(Spacer(1, 8 * mm))

    # Доставка и открытка
    details = []
    if order.delivery_address:
        details.append(f"<b>Адрес доставки:</b> {order.delivery_address}")
    if order.delivery_time:
        details.append(f"<b>Дата и время:</b> {order.delivery_time}")
    if order.recipient_name or order.recipient_phone:
        details.append(f"<b>Получатель:</b> {order.recipient_name or ''} {order.recipient_phone or ''}")
    if order.card_text:
        details.append(f"<b>Текст открытки:</b> «{order.card_text}»")
    if order.comment:
        details.append(f"<b>Пожелания:</b> {order.comment}")
    if details:
        story.append(Paragraph("Детали заказа", s["h"]))
        story.append(Spacer(1, 2 * mm))
        for d in details:
            story.append(Paragraph(d, s["base"]))
        story.append(Spacer(1, 8 * mm))

    # Блок оплаты
    payment = shop.get("payment")
    if payment and invoice.total > 0 and not invoice.has_unknown:
        base_dir = Path(shop.get("_base_dir", "."))
        if payment_kind(payment) == "kaspi":
            story.append(_kaspi_box(payment, invoice.total, number, base_dir, s))
        else:
            story.append(_gost_box(payment, invoice.total, number, s))

    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("Спасибо, что выбрали нас! Счёт сформирован автоматически сервисом «Флорачек».",
                           s["muted"]))

    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Счёт № {number}", author=shop["name"])
    doc.build(story)
    return path


def _boxed(left, right, left_width: float = 0) -> Table:
    """Рамка оплаты: слева QR, справа текст (без QR — только текст)."""
    if left is None:
        box = Table([[right]], colWidths=[172 * mm])
    else:
        box = Table([[left, right]], colWidths=[left_width, 172 * mm - left_width])
    box.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.8, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return box


def _kaspi_box(payment: dict, total: int, number: int, base_dir: Path, s: dict):
    """Kaspi QR магазина + сумма и номер заказа, которые клиент вводит сам."""
    p = {k: escape(str(v)) for k, v in payment.items() if isinstance(v, (str, int))}
    lines = [f"<b>Оплата через Kaspi</b>"]
    qr = kaspi_qr(payment, base_dir)
    if qr:
        lines.append("Откройте приложение Kaspi.kz, нажмите «Kaspi QR» и наведите камеру на код.")
    lines.append(f"Сумма к оплате: <b>{money(total)}</b>. В комментарии укажите: <b>Заказ №{number}</b>.")
    if p.get("phone"):
        lines.append(f"{'Или переводом' if qr else 'Переводом'} на Kaspi по номеру <b>{p['phone']}</b>"
                     + (f" ({p['recipient']})" if p.get("recipient") else "") + ".")
    requisites = ", ".join(x for x in (
        p.get("recipient") if not p.get("phone") else None,
        f"БИН/ИИН {p['bin']}" if p.get("bin") else None,
        f"ИИК {p['iik']}" if p.get("iik") else None,
        p.get("bank_name"),
        f"БИК {p['bik']}" if p.get("bik") else None,
        f"Кбе {p['kbe']}" if p.get("kbe") else None,
    ) if x)
    text = "<br/>".join(lines)
    if requisites:
        text += f"<br/><br/><font color='#6B6B6B' size='8'>Реквизиты: {requisites}</font>"
    paragraph = Paragraph(text, s["base"])
    if not qr:
        return _boxed(None, paragraph)
    png, ratio = qr
    width = 40 * mm
    height = width * ratio
    if height > 70 * mm:  # высокий «стикер» Kaspi — ограничиваем по высоте
        height, width = 70 * mm, 70 * mm / ratio
    return _boxed(Image(io.BytesIO(png), width=width, height=height), paragraph, width + 16)


def _gost_box(payment: dict, total: int, number: int, s: dict):
    """QR по ГОСТ Р 56042-2014: реквизиты и сумма заполняются в приложении банка сами."""
    payload = payment_payload(payment, total, f"Оплата заказа №{number}")
    qr = Image(io.BytesIO(qr_png(payload)), width=38 * mm, height=38 * mm)
    text = Paragraph(
        "<b>Оплата по QR-коду</b><br/>Откройте приложение банка, выберите «Оплата по QR» "
        "и наведите камеру на код — реквизиты и сумма заполнятся автоматически."
        f"<br/><br/><font color='#6B6B6B' size='8'>Получатель: {escape(payment['recipient'])}, "
        f"р/с {escape(payment['account'])}, {escape(payment['bank_name'])}, БИК {escape(payment['bic'])}</font>",
        s["base"],
    )
    return _boxed(qr, text, 44 * mm)
