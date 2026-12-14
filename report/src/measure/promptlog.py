"""Prompt Log: варианты промпта извлечения заказа на локальной Qwen 3 (Ollama), подвыборка набора оценки.

Запуск из корня репозитория:  python <этот файл> <repo> <out.json>
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(sys.argv[1])
OUT = Path(sys.argv[2])
sys.path.insert(0, str(REPO))

from flowercheck.catalog import Catalog  # noqa: E402
from flowercheck.config import load_config  # noqa: E402
from flowercheck.models import ParsedOrder  # noqa: E402
from flowercheck.parsers.claude import ORDER_SCHEMA, SYSTEM_TEMPLATE  # noqa: E402
from evaluation.run_eval import TODAY, evaluate_case, summarize  # noqa: E402

URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3-vl:8b-instruct"

cfg = load_config()
catalog = Catalog.load(cfg.price_list)
cases = json.loads((REPO / "evaluation" / "dataset.json").read_text(encoding="utf-8"))

# подвыборка: по 3 заказа каждого уровня (первые по порядку)
subset, seen = [], {}
for c in cases:
    if seen.get(c["level"], 0) < 3:
        subset.append(c)
        seen[c["level"]] = seen.get(c["level"], 0) + 1

TABLE = catalog.prompt_table()
FULL = SYSTEM_TEMPLATE.format(catalog=TABLE)

ROLE = ("Ты разбираешь заказы, которые флорист цветочного магазина надиктовал голосом, "
        "и превращаешь их в структурированный заказ.")
BASIC_RULES = """Правила:
- Для каждой позиции укажи sku из прайса. Если такого товара в прайсе нет, поставь sku = null.
- quantity — целое число; если количество не названо, ставь 1. Числа словами переводи в цифры."""

FEWSHOT = """

Примеры:
Сегодня 02.12.2026. Заказ: «Для Ольги семь белых роз и плёнка, доставка на Абая 10 завтра к пяти, открытка: люблю»
Ответ: {"customer_name": "Ольга", "customer_phone": null, "items": [{"sku": "rose_white", "spoken_name": "белые розы", "quantity": 7}, {"sku": "wrap_film", "spoken_name": "плёнка", "quantity": 1}], "delivery_address": "ул. Абая, д. 10", "delivery_time": "03.12, 17:00", "recipient_name": null, "recipient_phone": null, "card_text": "Люблю", "comment": null}
Заказ: «Хризантем штук пять и рускуса пару веток»
Ответ: {"customer_name": null, "customer_phone": null, "items": [{"sku": "chrysanthemum", "spoken_name": "хризантемы", "quantity": 5}, {"sku": "ruscus", "spoken_name": "рускус", "quantity": 2}], "delivery_address": null, "delivery_time": null, "recipient_name": null, "recipient_phone": null, "card_text": null, "comment": null}
Количество может стоять после названия («роз штук двадцать» → 20), «десяток» = 10, «дюжина» = 12, «полтора десятка» = 15, «столько же» — то же количество, что у предыдущей позиции."""

VARIANTS = [
    ("P1", "Простая просьба без контекста", "Извлеки из текста заказ цветочного магазина.", True, 0.0, False),
    ("P2", "+ прайс магазина", "Извлеки из текста заказ цветочного магазина.\n\nПрайс магазина:\n" + TABLE, True, 0.0, False),
    ("P3", "+ роль и правила для позиций и количеств", ROLE + "\n\nПрайс магазина:\n" + TABLE + "\n\n" + BASIC_RULES, True, 0.0, False),
    ("P4", "+ правила для времени, имён, адреса, открытки (промпт продукта)", FULL, True, 0.0, False),
    ("P5", "+ примеры (few-shot) и правила составных количеств", FULL + FEWSHOT, True, 0.0, False),
    ("P6", "P5 без JSON-схемы (только «ответь JSON»)", FULL + FEWSHOT + "\n\nОтветь только JSON с полями: customer_name, customer_phone, items (sku, spoken_name, quantity), delivery_address, delivery_time, recipient_name, recipient_phone, card_text, comment.", False, 0.0, False),
]


def ask(system: str, user: str, schema: bool, temperature: float) -> tuple[ParsedOrder, float]:
    body = {"model": MODEL, "stream": False,
            "options": {"temperature": temperature, "num_ctx": 4096, "num_predict": 700},
            "format": ORDER_SCHEMA if schema else "json",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    t = time.perf_counter()
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as r:
        data = json.loads(r.read())
    content = data["message"]["content"]
    raw = json.loads(content)
    raw.setdefault("items", [])
    for it in raw["items"]:
        it.setdefault("sku", None)
        it.setdefault("spoken_name", it.get("name") or "")
        it.setdefault("quantity", 1)
    for k in ("customer_name", "customer_phone", "delivery_address", "delivery_time",
              "recipient_name", "recipient_phone", "card_text", "comment"):
        raw.setdefault(k, None)
    return ParsedOrder.model_validate(raw), time.perf_counter() - t


class QwenParser:
    def __init__(self, system, schema, temperature):
        self.system, self.schema, self.temperature = system, schema, temperature
        self.name = "Qwen"
        self.times = []

    def parse(self, text, today):
        order, sec = ask(self.system, f"Сегодня {today:%d.%m.%Y}.\n\nНадиктованный заказ:\n«{text}»",
                         self.schema, self.temperature)
        self.times.append(sec)
        return order

    def apply_correction(self, order, text, today):
        current = json.dumps(order.model_dump(), ensure_ascii=False, indent=2)
        new, sec = ask(self.system, f"Сегодня {today:%d.%m.%Y}.\n\nТекущий заказ (JSON):\n{current}\n\n"
                                    f"Флорист внёс правку:\n«{text}»\n\nПримени правку и верни полный обновлённый заказ.",
                       self.schema, self.temperature)
        self.times.append(sec)
        return new


results = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
for vid, desc, system, schema, temp, _ in VARIANTS:
    if vid in results:
        continue
    parser = QwenParser(system, schema, temp)
    rows = []
    for c in subset:
        row = evaluate_case(c, parser, catalog)
        rows.append(row)
        print(vid, c["id"], "OK" if row["all_ok"] else "x", row.get("error", ""), flush=True)
    s = summarize(rows)
    errors = [{"id": r["id"], "level": r["level"], "text": next(c["text"] for c in subset if c["id"] == r["id"]),
               "pred": r["pred_lines"], "gold": next(c["lines"] for c in subset if c["id"] == r["id"]),
               "fields": {k: v for k, v in r["fields"].items() if not v}, "pred_fields": r["pred_fields"],
               "error": r.get("error")}
              for r in rows if not r["all_ok"]]
    results[vid] = {"desc": desc, "summary": s, "errors": errors,
                    "sec_median": sorted(parser.times)[len(parser.times) // 2] if parser.times else None,
                    "ids": [c["id"] for c in subset]}
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print("done")
