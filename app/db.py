"""SQLite helpers shared across modules."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, Optional

from .config import DATA_DIR


ORDERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT,
  gateway_order_id TEXT,
  status TEXT,
  currency TEXT,
  amount REAL,
  data_json TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_status_change TIMESTAMP
)
"""


def db_path() -> Path:
    return DATA_DIR / "store.db"


def open_db() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


def ensure_orders_schema() -> None:
    """Ensure base orders table exists and contains expected columns."""
    with open_db() as conn:
        conn.execute(ORDERS_TABLE_SQL)
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(orders)")}
        except Exception:
            cols = set()
        if "last_status_change" not in cols:
            conn.execute("ALTER TABLE orders ADD COLUMN last_status_change TIMESTAMP")
        conn.execute("UPDATE orders SET last_status_change = COALESCE(last_status_change, created_at)")
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_source_status ON orders(source, status)")
        except Exception:
            pass


def insert_order(
    source: str,
    gateway_order_id: str,
    status: str,
    currency: Optional[str],
    amount: Optional[float],
    data: Dict[str, object],
) -> None:
    ensure_orders_schema()
    with open_db() as conn:
        conn.execute(
            "INSERT INTO orders (source, gateway_order_id, status, currency, amount, data_json, last_status_change) VALUES (?,?,?,?,?, ?, CURRENT_TIMESTAMP)",
            (
                source,
                gateway_order_id,
                status,
                currency or "",
                amount if amount is not None else None,
                json.dumps(data, ensure_ascii=False),
            ),
        )

