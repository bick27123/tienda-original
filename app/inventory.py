"""Inventory helpers: schema management and product stock utilities."""

from __future__ import annotations

from typing import Dict, List, Optional

from .db import open_db


def ensure_inventory_schema() -> None:
    with open_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inventory (
              product_id TEXT PRIMARY KEY,
              stock INTEGER NOT NULL DEFAULT 0,
              updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def pid_clean(pid: str) -> str:
    value = (pid or "").strip()
    if len(value) >= 2 and (
        (value.startswith('"') and value.endswith('"'))
        or (value.startswith("'") and value.endswith("'"))
    ):
        value = value[1:-1].strip()
    return value


def inventory_get(pid: str) -> Optional[int]:
    ensure_inventory_schema()
    clean = pid_clean(pid)
    with open_db() as conn:
        row = conn.execute("SELECT stock FROM inventory WHERE product_id=?", (clean,)).fetchone()
    return int(row["stock"]) if row else None


def inventory_all() -> Dict[str, int]:
    ensure_inventory_schema()
    with open_db() as conn:
        rows = conn.execute("SELECT product_id, stock FROM inventory").fetchall()
    agg: Dict[str, int] = {}
    for row in rows:
        raw = row["product_id"]
        clean = pid_clean(raw)
        agg[clean] = agg.get(clean, 0) + int(row["stock"])
    return agg


def inventory_set(pid: str, stock: int) -> None:
    stock = max(0, int(stock))
    clean = pid_clean(pid)
    ensure_inventory_schema()
    with open_db() as conn:
        conn.execute(
            """
            INSERT INTO inventory(product_id, stock, updated_at)
            VALUES(?,?, CURRENT_TIMESTAMP)
            ON CONFLICT(product_id) DO UPDATE SET stock=excluded.stock, updated_at=CURRENT_TIMESTAMP
            """,
            (clean, stock),
        )
        quoted = f'"{clean}"'
        row = conn.execute("SELECT stock FROM inventory WHERE product_id=?", (quoted,)).fetchone()
        if row:
            conn.execute(
                "UPDATE inventory SET stock=stock+?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?",
                (int(row["stock"]), clean),
            )
            conn.execute("DELETE FROM inventory WHERE product_id=?", (quoted,))


def inventory_add(pid: str, delta: int) -> int:
    ensure_inventory_schema()
    clean = pid_clean(pid)
    with open_db() as conn:
        current = conn.execute("SELECT stock FROM inventory WHERE product_id=?", (clean,)).fetchone()
        if current:
            new_value = max(0, int(current["stock"]) + int(delta))
            conn.execute(
                "UPDATE inventory SET stock=?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?",
                (new_value, clean),
            )
        else:
            new_value = max(0, int(delta))
            conn.execute("INSERT INTO inventory(product_id, stock) VALUES(?,?)", (clean, new_value))
        quoted = f'"{clean}"'
        q = conn.execute("SELECT stock FROM inventory WHERE product_id=?", (quoted,)).fetchone()
        if q:
            conn.execute(
                "UPDATE inventory SET stock=stock+?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?",
                (int(q["stock"]), clean),
            )
            conn.execute("DELETE FROM inventory WHERE product_id=?", (quoted,))
            cur2 = conn.execute(
                "SELECT stock FROM inventory WHERE product_id=?",
                (clean,),
            ).fetchone()
            if cur2:
                new_value = int(cur2["stock"])
    return new_value


def resolve_product_id(query: str, catalog_index: Dict[str, Dict[str, object]]) -> Optional[str]:
    q = pid_clean(query)
    ql = (q or "").strip().lower()
    if not ql:
        return None
    if q in catalog_index:
        return q
    for pid in catalog_index.keys():
        if pid.lower() == ql:
            return pid
    for pid, product in catalog_index.items():
        name = (product.get("name") or "").lower()
        if ql in pid.lower() or (ql and ql in name):
            return pid
    return None


def attach_stock(products: List[Dict[str, object]]) -> None:
    try:
        stocks = inventory_all()
    except Exception:
        return
    for product in products:
        pid = product.get("id")
        if pid and pid in stocks:
            product["stock"] = int(stocks[pid])

