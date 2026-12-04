"""Регрессионные тесты: каждая найденная и исправленная ошибка закреплена здесь,
чтобы она не вернулась. Плюс проверка надёжности (потоки, сбои, ограничения Whisper).

Запуск:  python -m pytest -q
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from evaluation.metrics import wer
from flowercheck import invoice_pdf
from flowercheck.catalog import Catalog
from flowercheck.models import ParsedOrder
from flowercheck.parsers import FallbackParser
from flowercheck.parsers.rules import RulesParser
from flowercheck.pricing import build_invoice
from flowercheck.storage import OrderStore
from flowercheck.stt import decode_audio, is_hallucination

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 2)
SHOP = {"name": "Тестовый магазин", "payment": {
    "recipient": "ИП Тест", "account": "1", "bank_name": "Банк", "bic": "2", "corr_account": "3"}}


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(ROOT / "data" / "price_list.csv")


@pytest.fixture(scope="module")
def parser(catalog):
    return RulesParser(catalog)


# --- ошибка: «SQLite objects created in a thread can only be used in that same thread» ---

def test_store_works_from_worker_threads(parser, catalog, tmp_path):
    store = OrderStore(tmp_path / "orders.db")  # создаём в главном потоке, как бот
    invoice = build_invoice(parser.parse("пятнадцать красных роз", TODAY), catalog)
    with ThreadPoolExecutor(max_workers=8) as pool:
        numbers = list(pool.map(lambda _: store.save(invoice, chat_id=1), range(20)))
    assert sorted(numbers) == list(range(1, 21))  # номера счетов уникальны, ничего не потерялось
    count, total = store.stats_today(chat_id=1)
    assert count == 20 and total == 20 * invoice.total


# --- ошибка: гонка при регистрации шрифтов («Can't map determine family/bold/italic») ---

def test_pdf_renders_in_parallel(parser, catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(invoice_pdf, "_fonts_ready", False)
    invoice = build_invoice(parser.parse("семь пионов, крафт", TODAY), catalog)
    barrier = threading.Barrier(6)

    def render(i):
        barrier.wait()  # стартуем все потоки одновременно
        return invoice_pdf.render_invoice(invoice, SHOP, tmp_path / f"{i}.pdf")

    with ThreadPoolExecutor(max_workers=6) as pool:
        paths = list(pool.map(render, range(6)))
    assert all(p.read_bytes().startswith(b"%PDF") for p in paths)


# --- ошибка: «open() got an unexpected keyword argument 'metadata_errors'» (PyAV 19) ---

def test_decode_telegram_voice(tmp_path):
    import av

    path = tmp_path / "voice.ogg"
    rate = 48000
    tone = (0.3 * np.sin(2 * np.pi * 440 * np.arange(rate) / rate) * 32767).astype(np.int16)
    with av.open(str(path), mode="w") as container:  # ogg/opus — формат голосовых Telegram
        stream = container.add_stream("libopus", rate=rate, layout="mono")
        for i in range(0, rate, 960):
            frame = av.AudioFrame.from_ndarray(tone[i:i + 960].reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate, frame.pts = rate, i
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)

    audio = decode_audio(path)
    assert audio.dtype == np.float32
    assert abs(len(audio) / 16000 - 1.0) < 0.05  # 1 секунда при 16 кГц
    assert 0.2 < np.abs(audio).max() <= 1.0


# --- ограничение Whisper: «галлюцинации» на тишине ---

@pytest.mark.parametrize("text, no_speech, logprob, expected", [
    ("Продолжение следует...", 0.1, -0.2, True),
    ("Субтитры сделал DimaTorzok", 0.1, -0.2, True),
    ("Пятнадцать красных роз", 0.9, -1.5, True),   # модель сама не уверена, что это речь
    ("Пятнадцать красных роз", 0.9, -0.3, False),  # тихо, но текст уверенный
    ("Пятнадцать красных роз", 0.05, -0.3, False),
])
def test_hallucination_filter(text, no_speech, logprob, expected):
    assert is_hallucination(text, no_speech, logprob) is expected


# --- ошибки, найденные оценкой на размеченном наборе ---

def test_time_preposition_inside_word(parser):
    """«Пушки|на 10» и «шту|к двадцать» раньше читались как время доставки."""
    order = parser.parse("Семь пионов. Доставка на Пушкина 10 сегодня к 19:30.", TODAY)
    assert order.delivery_time == "02.12, 19:30"
    assert order.delivery_address == "Пушкина 10"
    assert parser.parse("роз красных штук двадцать", TODAY).delivery_time is None


def test_name_ending_eya(parser):
    assert parser.parse("Счёт для Сергея: одиннадцать альстромерий", TODAY).customer_name == "Сергей"


# --- типовые ошибки Whisper, найденные на озвученном наборе ---

@pytest.mark.parametrize("heard, expected", [
    ("Семпионов, лента.", "семь пионов, лента."),
    ("треевкалипта, крафт", "три евкалипта, крафт"),
    ("Доставка на Садовую 3 послезавтрак пяти.", "Доставка на Садовую 3 послезавтра к пяти."),
    ("Чёт для Марии", "счёт для Марии"),
    ("к 19 часов 30 минут", "к 19:30"),
    ("пятнадцать тюльпанов, семь пионов", "пятнадцать тюльпанов, семь пионов"),  # норму не трогаем
])
def test_fix_transcript(catalog, heard, expected):
    from flowercheck.parsers.rules import fix_transcript

    assert fix_transcript(heard, catalog) == expected


def test_glued_number_parsed(parser):
    order = parser.parse("Семпионов и лента", TODAY)
    assert {i.sku: i.quantity for i in order.items} == {"peony": 7, "ribbon": 1}


# --- отказоустойчивость: Claude недоступен → офлайн-правила ---

class BrokenParser:
    name = "сломанный"

    def parse(self, text, today):
        raise ConnectionError("нет интернета")

    def apply_correction(self, order, text, today):
        raise ConnectionError("нет интернета")


def test_fallback_to_rules(parser):
    fallback = FallbackParser(BrokenParser(), parser)
    order = fallback.parse("пятнадцать красных роз", TODAY)
    assert [(i.sku, i.quantity) for i in order.items] == [("rose_red", 15)]
    order = fallback.apply_correction(order, "не пятнадцать а семнадцать роз", TODAY)
    assert order.items[0].quantity == 17


# --- цены не может «придумать» модель: сумма всегда считается по прайсу ---

def test_price_comes_from_catalog_not_from_model(catalog):
    order = ParsedOrder.model_validate({"items": [{"sku": "rose_red", "spoken_name": "розы", "quantity": 3}]})
    invoice = build_invoice(order, catalog)
    assert invoice.total == 3 * catalog.get("rose_red").price
    fake = ParsedOrder.model_validate({"items": [{"sku": "golden_rose", "spoken_name": "золотая роза",
                                                  "quantity": 1}]})
    assert build_invoice(fake, catalog).has_unknown  # выдуманный товар не получит цену


# --- метрика WER ---

def test_wer_counts_numbers_as_equal():
    assert wer("двадцать пять тюльпанов", "25 тюльпанов") == (0, 2)
    assert wer("семь пионов", "семь пеонов") == (1, 2)
