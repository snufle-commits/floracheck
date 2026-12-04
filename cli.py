"""Консольная проверка без Telegram.

Примеры:
    python cli.py "пятнадцать красных роз, крафт, доставка на Ленина 5 к шести"
    python cli.py --audio voice.ogg
    python cli.py --parser rules "семь пионов и лента"
    python cli.py "пятнадцать красных роз" --fix "не пятнадцать, а семнадцать"
"""

import argparse
import re
import sys
from pathlib import Path

from flowercheck.invoice_pdf import rub
from flowercheck.service import FlowerCheck
from flowercheck.texts import courier_message, draft_message


def plain(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html)


def main():
    ap = argparse.ArgumentParser(description="Флорачек: заказ голосом/текстом → PDF-счёт")
    ap.add_argument("text", nargs="?", help="текст заказа")
    ap.add_argument("--audio", type=Path, help="аудиофайл с заказом (ogg, mp3, wav)")
    ap.add_argument("--parser", choices=["claude", "claude-only", "rules"], help="чем разбирать заказ (по умолчанию — auto)")
    ap.add_argument("--fix", action="append", default=[], help="правка к заказу (можно несколько)")
    ap.add_argument("--no-pdf", action="store_true", help="не создавать PDF")
    args = ap.parse_args()

    if not args.text and not args.audio:
        ap.error("передайте текст заказа или --audio")

    app = FlowerCheck(parser_kind=args.parser)
    print(f"Разбор заказов: {app.parser.name}\n")

    text = args.text
    if args.audio:
        print("Распознаю речь…")
        text = app.speech_to_text(args.audio)
        print(f"Текст: {text}\n")

    invoice = app.draft(text)
    for fix in args.fix:
        invoice = app.correct(invoice.order, fix)
        print(f"Правка: {fix}")
    print(plain(draft_message(invoice)))

    if args.no_pdf or not invoice.lines:
        return
    pdf = app.finalize(invoice, transcript=text)
    courier = courier_message(invoice)
    if courier:
        print("\n" + plain(courier))
    print(f"\n✅ Счёт №{invoice.number} сохранён: {pdf}")


if __name__ == "__main__":
    sys.exit(main())
