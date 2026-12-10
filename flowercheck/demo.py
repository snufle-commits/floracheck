"""Демо-база для показа веб-панели: ~300 правдоподобных заказов за последние 2,5 месяца.

    python -m flowercheck.demo                 # создаёт data/demo_orders.db
    $env:DB_PATH="data/demo_orders.db"; python -m flowercheck.web
    python -m flowercheck.demo postgresql://…/flowercheck_demo   # в базу PostgreSQL (она должна быть пустой)

Рабочая база не трогается: в непустую базу PostgreSQL демо пишет только с флагом --replace. Заказы проходят тот же путь, что и настоящие:
прайс → счёт → сохранение со статусами и историей.
"""

import argparse
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .catalog import Catalog
from .config import ROOT
from .db import is_postgres_url
from .models import ParsedItem, ParsedOrder
from .pricing import build_invoice
from .storage import OrderStore

NAMES = ["Анна", "Мария", "Елена", "Ольга", "Сергей", "Дмитрий", "Ирина", "Наталья", "Алексей", "Татьяна",
         "Екатерина", "Андрей", "Светлана", "Юлия", "Павел", "Виктория"]
STREETS = ["Ленина", "Мира", "Садовая", "Пушкина", "Гагарина", "Советская", "Лесная", "Набережная"]
CARDS = ["С днём рождения!", "Люблю тебя", "С годовщиной!", "Спасибо за всё", "С праздником, мама!", None, None]
BOUQUETS = [  # (позиции, вес) — типовые букеты магазина
    ([("rose_red", 15), ("eucalyptus", 3), ("wrap_kraft", 1)], 6),
    ([("rose_red", 25), ("ribbon", 1)], 3),
    ([("peony", 7), ("wrap_film", 1)], 5),
    ([("tulip", 25), ("ribbon", 1)], 5),
    ([("rose_white", 11), ("gypsophila", 2), ("wrap_kraft", 1)], 4),
    ([("eustoma", 9), ("pistachio", 3), ("wrap_film", 1)], 3),
    ([("rose_spray", 5), ("alstroemeria", 5), ("ruscus", 2), ("hatbox", 1)], 3),
    ([("chrysanthemum", 7), ("wrap_kraft", 1)], 2),
    ([("rose_pink", 19), ("eucalyptus", 2), ("hatbox", 1)], 2),
]
HOURS = [9, 10, 11, 11, 12, 12, 13, 14, 15, 16, 17, 17, 18, 18, 19, 20]


def generate(target: "Path | str", days: int = 75, seed: int = 7, replace: bool = False) -> int:
    """target — файл SQLite (пересоздаётся) или адрес PostgreSQL (пустая база или replace=True)."""
    rnd = random.Random(seed)
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
    if is_postgres_url(target):
        store = OrderStore(target)
        if store.db.fetchone("SELECT COUNT(*) FROM orders")[0]:
            if not replace:
                raise SystemExit("В этой базе уже есть заказы. Демо пишется только в пустую базу "
                                 "(или с флагом --replace, который удалит все заказы)")
            with store.db.transaction():
                store.db.execute("TRUNCATE status_history, orders RESTART IDENTITY")
    else:
        path = Path(target)
        if path.exists():
            path.unlink()
        store = OrderStore(path)
    regulars = rnd.sample(NAMES, 4)  # постоянные клиенты заказывают чаще
    today = date.today()
    count = 0
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        n = rnd.randint(2, 4) + (2 if day.weekday() >= 4 else 0) + (6 if (day.month, day.day) == (3, 7) else 0)
        for _ in range(n):
            created = datetime.combine(day, time(rnd.choice(HOURS), rnd.randrange(0, 60, 5)))
            if created > datetime.now():  # сегодняшние заказы — только уже оформленные
                created = datetime.now() - timedelta(minutes=rnd.randint(5, 180))
                if created.date() != day:
                    continue
            lines, _ = rnd.choices(BOUQUETS, weights=[w for _, w in BOUQUETS])[0]
            items = [ParsedItem(sku=sku, spoken_name=sku, quantity=max(1, q + rnd.choice([-2, 0, 0, 2])))
                     for sku, q in lines]
            delivery = rnd.random() < 0.6
            when = day + timedelta(days=rnd.choice([0, 0, 1]))
            name = rnd.choice(regulars if rnd.random() < 0.35 else NAMES)
            order = ParsedOrder(
                items=items,
                customer_name=name,
                customer_phone=_phone(name),
                delivery_address=f"ул. {rnd.choice(STREETS)}, {rnd.randint(1, 60)}, кв. {rnd.randint(1, 120)}" if delivery else None,
                delivery_time=f"{when:%d.%m}, {rnd.randint(10, 20)}:00" if delivery else None,
                card_text=rnd.choice(CARDS),
            )
            invoice = build_invoice(order, catalog)
            invoice.created_at = created
            oid = store.save(invoice, chat_id=1, created_by="Флорист")
            count += 1
            _advance(store, oid, created, back, delivery, rnd)
    return count


def _phone(name: str) -> str:
    """Вымышленный, но постоянный для клиента номер."""
    r = random.Random(name)
    code = r.choice(["701", "702", "705", "707", "747", "771", "775", "777"])  # мобильные коды Казахстана
    return f"+7 {code} {r.randint(100, 999)}-{r.randint(10, 99)}-{r.randint(10, 99)}"


def _advance(store: OrderStore, oid: int, created: datetime, back: int, delivery: bool, rnd: random.Random):
    """Двигает заказ по статусам так, как это делали бы флористы: старые выполнены, сегодняшние в работе."""
    at = created
    if rnd.random() < 0.05:
        store.set_status(oid, "cancelled", "Менеджер", at=at + timedelta(minutes=20))
        return
    full = ["assembling", "ready", "courier", "done"] if delivery else ["assembling", "ready", "done"]
    path = full if back > 1 else full[:rnd.randint(0, 3)]
    for status in path:
        at += timedelta(minutes=rnd.randint(15, 90))
        if at > datetime.now():
            break
        who = "Курьер Павел" if status == "done" and delivery else rnd.choice(["Ольга", "Ирина"])
        store.set_status(oid, status, who, at=at)
    if back > 2 or rnd.random() < 0.6:
        store.set_paid(oid, rnd.random() < 0.95, "Менеджер", at=min(created + timedelta(minutes=10), datetime.now()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(prog="python -m flowercheck.demo", description="Демо-база заказов")
    cli.add_argument("target", nargs="?", default=str(ROOT / "data" / "demo_orders.db"),
                     help="файл SQLite или адрес postgresql://… (по умолчанию data/demo_orders.db)")
    cli.add_argument("--replace", action="store_true", help="очистить непустую базу PostgreSQL")
    args = cli.parse_args()
    target = args.target if is_postgres_url(args.target) else Path(args.target)
    shown = "PostgreSQL" if is_postgres_url(args.target) else target
    print(f"Создано заказов: {generate(target, replace=args.replace)} → {shown}")
