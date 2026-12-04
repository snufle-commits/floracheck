"""Демо-база для показа веб-панели: ~300 правдоподобных заказов за последние 2,5 месяца.

    python -m flowercheck.demo                 # создаёт data/demo_orders.db
    $env:DB_PATH="data/demo_orders.db"; python -m flowercheck.web

Рабочая база data/orders.db не трогается. Заказы проходят тот же путь, что и настоящие:
прайс → счёт → сохранение со статусами и историей.
"""

import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .catalog import Catalog
from .config import ROOT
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


def generate(path: Path, days: int = 75, seed: int = 7) -> int:
    rnd = random.Random(seed)
    catalog = Catalog.load(ROOT / "data" / "price_list.csv")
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
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "demo_orders.db"
    print(f"Создано заказов: {generate(target)} → {target}")
