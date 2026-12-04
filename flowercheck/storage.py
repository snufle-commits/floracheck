"""Хранение заказов, их статусов и истории изменений в SQLite."""

import csv
import json
import re
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from .models import Invoice

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    chat_id     INTEGER,
    customer    TEXT,
    total       INTEGER NOT NULL,
    transcript  TEXT,
    order_json  TEXT NOT NULL,
    lines_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS status_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    field       TEXT NOT NULL,          -- status | paid
    value       TEXT NOT NULL,
    changed_at  TEXT NOT NULL,
    changed_by  TEXT
);
"""

# Колонки, добавленные позже: старые базы дополняются при запуске (миграция)
NEW_COLUMNS = {
    "status": "TEXT NOT NULL DEFAULT 'new'",
    "paid": "INTEGER NOT NULL DEFAULT 0",
    "updated_at": "TEXT",
}

# Жизненный цикл заказа
STATUSES = {
    "new": "🆕 Новый",
    "assembling": "🌷 Собирается",
    "ready": "✅ Готов",
    "courier": "🚚 У курьера",
    "done": "📦 Выполнен",
    "cancelled": "❌ Отменён",
}
FLOW = ["new", "assembling", "ready", "courier", "done"]
ACTIVE = ("new", "assembling", "ready", "courier")
SERVICE_SKUS = {"delivery", "card"}  # услуги, а не товары — в рейтинг позиций не попадают

ORDER_COLS = "id, created_at, chat_id, customer, total, status, paid, updated_at, order_json, lines_json"
DELIVERY = re.compile(r"(\d{2}\.\d{2})(?:,\s*(\d{1,2}:\d{2}))?")


def next_status(order: dict) -> str | None:
    """Следующий шаг: без адреса доставки заказ после «Готов» сразу выполнен (самовывоз)."""
    status = order["status"]
    if status in ("done", "cancelled"):
        return None
    if status == "ready" and not order["order"].get("delivery_address"):
        return "done"
    return FLOW[FLOW.index(status) + 1]


def prev_status(order: dict) -> str | None:
    """Шаг назад — чтобы исправить случайное нажатие."""
    status = order["status"]
    if status == "cancelled":
        return "new"
    if status == "new":
        return None
    prev = FLOW[FLOW.index(status) - 1]
    if prev == "courier" and not order["order"].get("delivery_address"):
        prev = "ready"
    return prev


def delivery_slot(order: dict) -> tuple[str | None, str | None]:
    """Дата («ДД.ММ») и время («ЧЧ:ММ») доставки из заказа, если названы."""
    m = DELIVERY.search(order["order"].get("delivery_time") or "")
    if not m:
        return None, None
    hour = m.group(2)
    if hour and len(hour) == 4:  # «9:00» → «09:00» для сортировки
        hour = "0" + hour
    return m.group(1), hour


class OrderStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        # Бот вызывает хранилище из рабочих потоков (asyncio.to_thread),
        # поэтому соединение общее для потоков, а доступ — под замком.
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self.conn.executescript(SCHEMA)
            existing = {row[1] for row in self.conn.execute("PRAGMA table_info(orders)")}
            for column, definition in NEW_COLUMNS.items():
                if column not in existing:
                    self.conn.execute(f"ALTER TABLE orders ADD COLUMN {column} {definition}")
            self.conn.commit()

    # --- запись -------------------------------------------------------------------

    def save(self, invoice: Invoice, chat_id: int | None = None, transcript: str | None = None,
             created_by: str | None = None) -> int:
        lines = [
            {"sku": l.sku, "name": l.name, "unit": l.unit, "quantity": l.quantity,
             "price": l.price, "amount": l.amount}
            for l in invoice.lines
        ]
        created = invoice.created_at.isoformat(timespec="seconds")
        with self._lock:
            cur = self.conn.execute(
                "INSERT INTO orders (created_at, chat_id, customer, total, transcript, order_json, lines_json,"
                " status, paid, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'new', 0, ?)",
                (
                    created,
                    chat_id,
                    invoice.order.customer_name,
                    invoice.total,
                    transcript,
                    invoice.order.model_dump_json(),
                    json.dumps(lines, ensure_ascii=False),
                    created,
                ),
            )
            self._log(cur.lastrowid, "status", "new", created_by, created)
            self.conn.commit()
        invoice.number = cur.lastrowid
        return cur.lastrowid

    def set_status(self, order_id: int, status: str, changed_by: str | None = None,
                   at: datetime | None = None) -> dict:
        if status not in STATUSES:
            raise ValueError(f"Неизвестный статус: {status}")
        return self._update(order_id, "status", status, changed_by, at)

    def set_paid(self, order_id: int, paid: bool, changed_by: str | None = None,
                 at: datetime | None = None) -> dict:
        return self._update(order_id, "paid", int(paid), changed_by, at)

    def _update(self, order_id: int, field: str, value, changed_by: str | None, at: datetime | None = None) -> dict:
        now = (at or datetime.now()).isoformat(timespec="seconds")
        with self._lock:
            cur = self.conn.execute(f"UPDATE orders SET {field} = ?, updated_at = ? WHERE id = ?",
                                    (value, now, order_id))
            if cur.rowcount == 0:
                raise KeyError(f"Заказа №{order_id} нет")
            self._log(order_id, field, str(value), changed_by, now)
            self.conn.commit()
        return self.get(order_id)

    def _log(self, order_id: int, field: str, value: str, changed_by: str | None, at: str):
        self.conn.execute(
            "INSERT INTO status_history (order_id, field, value, changed_at, changed_by) VALUES (?, ?, ?, ?, ?)",
            (order_id, field, value, at, changed_by))

    # --- чтение -------------------------------------------------------------------

    @staticmethod
    def _to_dict(row) -> dict:
        return {
            "id": row[0], "created_at": datetime.fromisoformat(row[1]), "chat_id": row[2],
            "customer": row[3], "total": row[4], "status": row[5], "paid": bool(row[6]),
            "updated_at": datetime.fromisoformat(row[7]) if row[7] else None,
            "order": json.loads(row[8]), "lines": json.loads(row[9]),
        }

    def get(self, order_id: int) -> dict | None:
        with self._lock:
            row = self.conn.execute(f"SELECT {ORDER_COLS} FROM orders WHERE id = ?", (order_id,)).fetchone()
        return self._to_dict(row) if row else None

    def history(self, order_id: int) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT field, value, changed_at, changed_by FROM status_history WHERE order_id = ? ORDER BY changed_at, id",
                (order_id,)).fetchall()
        return [{"field": r[0], "value": r[1], "changed_at": datetime.fromisoformat(r[2]), "changed_by": r[3]}
                for r in rows]

    def list_orders(self, statuses: tuple[str, ...] | None = None, unpaid: bool = False,
                    limit: int = 30) -> list[dict]:
        query, params = f"SELECT {ORDER_COLS} FROM orders WHERE 1=1", []
        if statuses:
            query += f" AND status IN ({','.join('?' * len(statuses))})"
            params += statuses
        if unpaid:
            query += " AND paid = 0 AND status != 'cancelled'"
        query += " ORDER BY id DESC LIMIT ?"
        with self._lock:
            rows = self.conn.execute(query, (*params, limit)).fetchall()
        return [self._to_dict(r) for r in rows]

    def for_day(self, day: date) -> list[dict]:
        """Заказы к выдаче в этот день: с доставкой на этот день или оформленные в этот день без даты.
        Отсортированы по времени доставки, заказы без времени — в конце."""
        since = (day - timedelta(days=60)).isoformat()
        with self._lock:
            rows = self.conn.execute(
                f"SELECT {ORDER_COLS} FROM orders WHERE status != 'cancelled' AND created_at >= ?",
                (since,)).fetchall()
        target = day.strftime("%d.%m")
        result = []
        for order in map(self._to_dict, rows):
            ddmm, hhmm = delivery_slot(order)
            if ddmm == target or (ddmm is None and order["created_at"].date() == day):
                result.append((hhmm or "99:99", order["id"], order))
        return [o for *_, o in sorted(result)]

    def report(self, today: date) -> dict:
        """Сводка для менеджера: выручка за день и неделю, заказы по статусам, неоплаченное."""
        week_start = today - timedelta(days=6)
        with self._lock:
            def total_since(d):
                return self.conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders "
                    "WHERE status != 'cancelled' AND created_at >= ?", (d.isoformat(),)).fetchone()
            day = total_since(today)
            week = total_since(week_start)
            by_status = dict(self.conn.execute(
                "SELECT status, COUNT(*) FROM orders WHERE created_at >= ? GROUP BY status",
                (week_start.isoformat(),)).fetchall())
            unpaid = self.conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders WHERE paid = 0 AND status != 'cancelled'"
            ).fetchone()
        return {"day": day, "week": week, "by_status": by_status, "unpaid": unpaid}

    def between(self, start: date | None, end: date) -> list[dict]:
        """Заказы, оформленные с start по end включительно (start=None — с самого начала)."""
        query, params = f"SELECT {ORDER_COLS} FROM orders WHERE created_at < ?", [
            (end + timedelta(days=1)).isoformat()]
        if start:
            query += " AND created_at >= ?"
            params.append(start.isoformat())
        with self._lock:
            rows = self.conn.execute(query + " ORDER BY id DESC", params).fetchall()
        return [self._to_dict(r) for r in rows]

    def analytics(self, start: date | None, end: date) -> dict:
        """Статистика для веб-панели: показатели, выручка по дням, статусы, товары, часы, клиенты.

        Выручка и средний чек считаются без отменённых заказов. Для сравнения
        берётся предыдущий период той же длины."""
        orders = self.between(start, end)
        if start is None:  # «всё время» начинается с первого заказа
            start = min((o["created_at"].date() for o in orders), default=end)
        valid = [o for o in orders if o["status"] != "cancelled"]
        revenue = sum(o["total"] for o in valid)

        length = (end - start).days + 1
        prev = [o for o in self.between(start - timedelta(days=length), start - timedelta(days=1))
                if o["status"] != "cancelled"]

        by_day = {start + timedelta(days=i): [0, 0] for i in range(length)}
        by_hour, by_weekday = [0] * 24, [0] * 7
        items: dict[str, dict] = {}
        customers: dict[str, dict] = {}
        delivery = 0
        for o in valid:
            created = o["created_at"]
            day = by_day.setdefault(created.date(), [0, 0])
            day[0] += 1
            day[1] += o["total"]
            by_hour[created.hour] += 1
            by_weekday[created.weekday()] += 1
            delivery += bool(o["order"].get("delivery_address"))
            for line in o["lines"]:
                if line.get("sku") in SERVICE_SKUS or not line.get("price"):
                    continue
                item = items.setdefault(line["name"], {"name": line["name"], "unit": line.get("unit", "шт"),
                                                       "quantity": 0, "revenue": 0, "orders": 0})
                item["quantity"] += line["quantity"]
                item["revenue"] += line["amount"]
                item["orders"] += 1
            name = (o["customer"] or "").strip()
            if name:
                c = customers.setdefault(name.lower(), {"name": name, "orders": 0, "revenue": 0,
                                                        "last": created})
                c["orders"] += 1
                c["revenue"] += o["total"]
                c["last"] = max(c["last"], created)

        statuses = {key: 0 for key in STATUSES}
        for o in orders:
            statuses[o["status"]] += 1
        with self._lock:
            active = self.conn.execute(
                f"SELECT COUNT(*) FROM orders WHERE status IN ({','.join('?' * len(ACTIVE))})", ACTIVE).fetchone()[0]
            unpaid = self.conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders WHERE paid = 0 AND status != 'cancelled'"
            ).fetchone()

        return {
            "start": start.isoformat(), "end": end.isoformat(),
            "kpi": {
                "orders": len(valid), "revenue": revenue,
                "avg_check": round(revenue / len(valid)) if valid else 0,
                "paid": sum(o["total"] for o in valid if o["paid"]),
                "cancelled": statuses["cancelled"],
                "delivery_share": round(delivery / len(valid), 3) if valid else 0,
                "prev_orders": len(prev), "prev_revenue": sum(o["total"] for o in prev),
                "active_now": active, "unpaid_count": unpaid[0], "unpaid_sum": unpaid[1],
            },
            "by_day": [{"date": d.isoformat(), "orders": v[0], "revenue": v[1]} for d, v in sorted(by_day.items())],
            "by_status": statuses,
            "by_hour": by_hour,
            "by_weekday": by_weekday,
            "top_items": sorted(items.values(), key=lambda i: -i["revenue"])[:10],
            "top_customers": [{**c, "last": c["last"].isoformat(timespec="minutes")}
                              for c in sorted(customers.values(), key=lambda c: (-c["revenue"], c["name"]))[:8]],
        }

    def export_csv(self, path: Path) -> Path:
        """Все заказы в CSV для Excel (точка с запятой, UTF-8 с BOM — так Excel откроет кириллицу)."""
        with self._lock:
            rows = self.conn.execute(f"SELECT {ORDER_COLS} FROM orders ORDER BY id").fetchall()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["№", "Создан", "Клиент", "Телефон", "Сумма", "Статус", "Оплачен",
                        "Адрес доставки", "Время доставки", "Состав"])
            for order in map(self._to_dict, rows):
                o = order["order"]
                items = "; ".join(f"{l['name']} × {l['quantity']}" for l in order["lines"])
                w.writerow([order["id"], f"{order['created_at']:%d.%m.%Y %H:%M}", order["customer"] or "",
                            o.get("customer_phone") or "", order["total"], STATUSES[order["status"]],
                            "да" if order["paid"] else "нет", o.get("delivery_address") or "",
                            o.get("delivery_time") or "", items])
        return path

    # --- совместимость со старыми вызовами ------------------------------------------------

    def recent(self, chat_id: int | None = None, limit: int = 10) -> list[dict]:
        orders = self.list_orders(limit=limit) if chat_id is None else [
            o for o in self.list_orders(limit=limit * 5) if o["chat_id"] == chat_id][:limit]
        return orders

    def stats_today(self, chat_id: int | None = None) -> tuple[int, int]:
        today = datetime.now().date().isoformat()
        query = "SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders WHERE created_at >= ? AND status != 'cancelled'"
        params: list = [today]
        if chat_id is not None:
            query += " AND chat_id = ?"
            params.append(chat_id)
        with self._lock:
            count, total = self.conn.execute(query, params).fetchone()
        return count, total
