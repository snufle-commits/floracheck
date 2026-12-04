"""Оценка качества разбора заказов на размеченном наборе (evaluation/dataset.json).

Примеры:
    python -m evaluation.run_eval                        # офлайн-правила
    python -m evaluation.run_eval --parser claude-only   # Claude без запасного (нужен ANTHROPIC_API_KEY)
    python -m evaluation.run_eval --audio                # весь конвейер: синтез речи → Whisper → разбор

Для --audio сначала озвучьте набор:  powershell -File evaluation\\make_audio.ps1
Результаты сохраняются в evaluation/results/.
"""

import argparse
import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

from flowercheck.catalog import Catalog
from flowercheck.config import load_config
from flowercheck.parsers import make_parser
from flowercheck.pricing import build_invoice

from .metrics import FIELDS, field_ok, gold_total, invoice_lines, item_counts, wer

HERE = Path(__file__).resolve().parent
TODAY = date(2026, 12, 2)  # фиксированная дата: «завтра» в эталоне — это 03.12
LEVELS = ("простой", "средний", "правки", "сложный")


def evaluate_case(case: dict, parser, catalog: Catalog, stt=None) -> dict:
    text = case["text"]
    row = {"id": case["id"], "level": case["level"]}

    if stt is not None:
        audio = HERE / "audio" / f"{case['id']:02d}.wav"
        start = time.perf_counter()
        text = stt(audio)
        row["stt_sec"] = time.perf_counter() - start
        row["heard"] = text
        row["wer_errors"], row["wer_words"] = wer(case["text"], text)

    start = time.perf_counter()
    try:
        order = parser.parse(text, TODAY)
        for fix in case.get("fixes", []):
            order = parser.apply_correction(order, fix, TODAY)
        error = None
    except Exception as e:  # сбой разборщика — тоже результат, считаем ответ неверным
        order, error = None, f"{type(e).__name__}: {e}"
    row["parse_sec"] = time.perf_counter() - start

    if order is None:
        pred_lines, pred_unknown, total, fields = {}, 0, 0, {f: None for f in FIELDS}
        row["error"] = error
    else:
        invoice = build_invoice(order, catalog)
        pred_lines, pred_unknown = invoice_lines(invoice)
        total = invoice.total
        fields = {f: getattr(order, f) for f in FIELDS}

    tp, fp, fn = item_counts(pred_lines, case["lines"])
    row.update(tp=tp, fp=fp, fn=fn, pred_lines=pred_lines, pred_unknown=pred_unknown)
    row["items_ok"] = pred_lines == case["lines"] and pred_unknown == case.get("unknown", 0)
    row["fields"] = {f: field_ok(f, fields[f], case) for f in FIELDS}
    row["pred_fields"] = fields
    row["total_ok"] = total == gold_total(case, catalog)
    row["all_ok"] = row["items_ok"] and all(row["fields"].values())
    return row


def summarize(rows: list[dict]) -> dict:
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    s = {
        "cases": len(rows),
        "items_precision": precision,
        "items_recall": recall,
        "items_f1": f1,
        "items_exact": sum(r["items_ok"] for r in rows) / len(rows),
        "total_exact": sum(r["total_ok"] for r in rows) / len(rows),
        "orders_fully_correct": sum(r["all_ok"] for r in rows) / len(rows),
        "fields": {f: sum(r["fields"][f] for r in rows) / len(rows) for f in FIELDS},
        "parse_sec_median": statistics.median(r["parse_sec"] for r in rows),
        "parse_sec_max": max(r["parse_sec"] for r in rows),
        "by_level": {},
    }
    for level in LEVELS:
        part = [r for r in rows if r["level"] == level]
        if part:
            s["by_level"][level] = {
                "cases": len(part),
                "orders_fully_correct": sum(r["all_ok"] for r in part) / len(part),
                "items_exact": sum(r["items_ok"] for r in part) / len(part),
            }
    if "wer_words" in rows[0]:
        s["wer"] = sum(r["wer_errors"] for r in rows) / sum(r["wer_words"] for r in rows)
        s["stt_sec_median"] = statistics.median(r["stt_sec"] for r in rows)
    return s


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def report_md(title: str, s: dict, rows: list[dict], dataset: dict[int, dict]) -> str:
    out = [f"# {title}", "", f"Заказов в наборе: {s['cases']}", ""]
    if "wer" in s:
        out += [f"- **WER распознавания речи:** {s['wer'] * 100:.1f}%",
                f"- Время распознавания (медиана): {s['stt_sec_median']:.2f} с"]
    out += [
        f"- **Заказ разобран полностью верно:** {pct(s['orders_fully_correct'])}",
        f"- Позиции и количества совпали: {pct(s['items_exact'])}",
        f"- Позиции: точность {pct(s['items_precision'])}, полнота {pct(s['items_recall'])}, "
        f"F1 {pct(s['items_f1'])}",
        f"- Итоговая сумма совпала: {pct(s['total_exact'])}",
        f"- Время разбора: медиана {s['parse_sec_median']:.3f} с, максимум {s['parse_sec_max']:.3f} с",
        "", "## Точность по полям", "",
        "| Поле | Верно |", "|---|---|",
        *[f"| {f} | {pct(v)} |" for f, v in s["fields"].items()],
        "", "## По уровням сложности", "",
        "| Уровень | Заказов | Полностью верно | Позиции верно |", "|---|---|---|---|",
        *[f"| {lvl} | {v['cases']} | {pct(v['orders_fully_correct'])} | {pct(v['items_exact'])} |"
          for lvl, v in s["by_level"].items()],
        "", "## Ошибки", "",
    ]
    for r in rows:
        if r["all_ok"]:
            continue
        case = dataset[r["id"]]
        out.append(f"**№{r['id']} ({r['level']})** — «{case['text']}»")
        if "heard" in r:
            out.append(f"- услышано: «{r['heard']}»")
        if r.get("error"):
            out.append(f"- сбой: {r['error']}")
        if not r["items_ok"]:
            out.append(f"- позиции: ожидалось {case['lines']}"
                       + (f" + {case['unknown']} нет в прайсе" if case.get("unknown") else "")
                       + f", получено {r['pred_lines']}"
                       + (f" + {r['pred_unknown']} нет в прайсе" if r["pred_unknown"] else ""))
        for f, ok in r["fields"].items():
            if not ok:
                gold = case.get("address") if f == "delivery_address" else case.get(f)
                out.append(f"- {f}: ожидалось {gold!r}, получено {r['pred_fields'][f]!r}")
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--parser", default="rules", choices=["rules", "claude-only", "claude"])
    ap.add_argument("--audio", action="store_true", help="распознавать озвученные заказы Whisper'ом")
    ap.add_argument("--whisper", default=None, help="размер модели Whisper (по умолчанию из .env)")
    args = ap.parse_args()

    config = load_config()
    catalog = Catalog.load(config.price_list)
    parser = make_parser(config, catalog, args.parser)
    cases = json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))

    stt = None
    if args.audio:
        from flowercheck.stt import transcribe

        missing = [c["id"] for c in cases if not (HERE / "audio" / f"{c['id']:02d}.wav").exists()]
        if missing:
            sys.exit(f"Нет аудио для заказов {missing}. Запустите: powershell -File evaluation\\make_audio.ps1")
        size = args.whisper or config.whisper_model
        hint = catalog.vocabulary_hint()
        stt = lambda path: transcribe(path, model_size=size, device=config.whisper_device, vocabulary_hint=hint)
        stt(HERE / "audio" / "01.wav")  # прогрев: загрузка модели не должна попасть в замер

    rows = []
    for case in cases:
        row = evaluate_case(case, parser, catalog, stt)
        rows.append(row)
        mark = "✓" if row["all_ok"] else "✗"
        print(f"{mark} №{case['id']:>2} [{case['level']}] {row['parse_sec']:.3f} с"
              + (f", речь {row['stt_sec']:.1f} с" if stt else ""))

    s = summarize(rows)
    name = args.parser + (f"_audio_{args.whisper or config.whisper_model}" if args.audio else "")
    title = f"Оценка: {parser.name}" + (f" + Whisper {args.whisper or config.whisper_model}" if args.audio else "")
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    (results / f"{name}.json").write_text(
        json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    md = report_md(title, s, rows, {c["id"]: c for c in cases})
    (results / f"{name}.md").write_text(md, encoding="utf-8")

    print()
    print(md.split("## Ошибки")[0])
    print(f"Подробности: {results / (name + '.md')}")


if __name__ == "__main__":
    main()
