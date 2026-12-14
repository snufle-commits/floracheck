"""Тест-кейсы распознавания речи: тишина, шум, короткая запись, заказы из набора."""
import json
import random
import struct
import sys
import time
import wave
from pathlib import Path

REPO = Path(sys.argv[1])
OUT = Path(sys.argv[2])
sys.path.insert(0, str(REPO))
from flowercheck.catalog import Catalog  # noqa: E402
from flowercheck.config import load_config  # noqa: E402
from flowercheck.stt import transcribe  # noqa: E402

tmp = OUT.parent / "wav"
tmp.mkdir(exist_ok=True)


def write(name, seconds, amp):
    path = tmp / name
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        rnd = random.Random(1)
        w.writeframes(b"".join(struct.pack("<h", int(rnd.uniform(-amp, amp))) for _ in range(int(16000 * seconds))))
    return path


cfg = load_config()
hint = Catalog.load(cfg.price_list).vocabulary_hint()
cases = [
    ("W1", "Тишина 4 с", write("silence.wav", 4, 0), "Пустой текст, без «Продолжение следует»"),
    ("W2", "Белый шум 4 с (шум магазина)", write("noise.wav", 4, 2500), "Пустой текст или отказ"),
    ("W3", "Слишком короткая запись 0,2 с", write("short.wav", 0.2, 500), "Пустой текст без запуска модели"),
    ("W4", "Заказ №9 из набора", REPO / "evaluation/audio/09.wav", "Названия позиций прайса распознаны"),
    ("W5", "Заказ №12 из набора (телефон)", REPO / "evaluation/audio/12.wav", "Телефон распознан цифрами"),
    ("W6", "Заказ №7 из набора (открытка)", REPO / "evaluation/audio/07.wav", "Текст открытки распознан"),
]
res = []
for cid, desc, path, expect in cases:
    t = time.perf_counter()
    text = transcribe(path, model_size="small", device="cpu", vocabulary_hint=hint)
    res.append({"id": cid, "desc": desc, "expect": expect, "got": text, "sec": round(time.perf_counter() - t, 2)})
    print(cid, repr(text), flush=True)
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
