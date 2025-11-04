"""Orders-related database helpers and reporting."""

from __future__ import annotations
import csv
import json

import io
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Any

from .catalog import current_catalog_index
from .db import ensure_orders_schema, open_db
from .inventory import ensure_inventory_schema, inventory_all, inventory_get

CONTACT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS order_contacts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  gateway_order_id TEXT,
  name TEXT,
  phone TEXT,
  address TEXT,
  note TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

ORDER_NOTES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS order_notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  gateway_order_id TEXT NOT NULL,
  admin TEXT,
  status TEXT,
  note TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

ALLOWED_STATUS: Sequence[str] = (
    "pending",
    "review",
    "approved",
    "rejected",
    "completed",
    "cancelled",
)


def ensure_contact_schema() -> None:
    with open_db() as conn:
        conn.execute(CONTACT_TABLE_SQL)


def ensure_order_notes_schema() -> None:
    with open_db() as conn:
        conn.execute(ORDER_NOTES_TABLE_SQL)


def _parse_date_arg(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        dt = datetime.strptime(value, "%Y-%m-%d")
        return dt.strftime("%Y-%m-%d 00:00:00")
    except ValueError:
        return None


def _parse_date_end(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        dt = datetime.strptime(value, "%Y-%m-%d") + timedelta(days=1)
        return dt.strftime("%Y-%m-%d 00:00:00")
    except ValueError:
        return None


def build_admin_orders_filters(
    args: Mapping[str, str],
    *,
    force_source: Optional[str] = None,
    allow_status: bool = True,
    allow_search: bool = True,
) -> Tuple[str, List[str]]:
    where: List[str] = []
    params: List[str] = []
    source = force_source if force_source is not None else (args.get("source") or "").strip()
    if source:
        where.append("source = ?")
        params.append(source)
    status = (args.get("status") or "").strip()
    if allow_status and status:
        where.append("LOWER(status) = LOWER(?)")
        params.append(status)
    q = (args.get("q") or "").strip()
    if allow_search and q:
        like = f"%{q.lower()}%"
        where.append("(LOWER(gateway_order_id) LIKE ? OR LOWER(data_json) LIKE ?)")
        params.extend([like, like])
    from_iso = _parse_date_arg(args.get("from"))
    if from_iso:
        where.append("created_at >= ?")
        params.append(from_iso)
    to_iso = _parse_date_end(args.get("to"))
    if to_iso:
        where.append("created_at < ?")
        params.append(to_iso)
    clause = " WHERE " + " AND ".join(where) if where else ""
    return clause, params


def fetch_orders(args: Mapping[str, str], limit: int, offset: int) -> List[Dict[str, object]]:
    ensure_orders_schema()
    where_clause, base_params = build_admin_orders_filters(args)
    sql = (
        "SELECT id, source, gateway_order_id, status, currency, amount, created_at, last_status_change "
        f"FROM orders{where_clause} ORDER BY id DESC LIMIT ? OFFSET ?"
    )
    params = list(base_params) + [limit, offset]
    with open_db() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]


def fetch_recent_orders(limit: int = 200) -> List[Dict[str, object]]:
    """Return the most recent orders limited by the given amount."""
    ensure_orders_schema()
    limit_value = max(1, int(limit or 0))
    with open_db() as conn:
        rows = conn.execute(
            "SELECT id, source, gateway_order_id, status, currency, amount, created_at FROM orders ORDER BY id DESC LIMIT ?",
            (limit_value,),
        ).fetchall()
    return [dict(row) for row in rows]


def fetch_order_detail(gateway_order_id: str) -> Optional[Dict[str, Any]]:
    """Return a single order with contacts, notes and raw payload data."""
    ensure_orders_schema()
    ensure_contact_schema()
    ensure_order_notes_schema()
    with open_db() as conn:
        order_row = conn.execute(
            "SELECT id, source, gateway_order_id, status, currency, amount, data_json, created_at, last_status_change FROM orders WHERE gateway_order_id=?",
            (gateway_order_id,),
        ).fetchone()
        if not order_row:
            return None
        contacts = conn.execute(
            "SELECT name, phone, address, note, created_at FROM order_contacts WHERE gateway_order_id=? ORDER BY id DESC",
            (gateway_order_id,),
        ).fetchall()
        notes = conn.execute(
            "SELECT admin, status, note, created_at FROM order_notes WHERE gateway_order_id=? ORDER BY id DESC",
            (gateway_order_id,),
        ).fetchall()
    raw_payload = order_row["data_json"] or ""
    try:
        payload = json.loads(raw_payload) if raw_payload else {}
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    result: Dict[str, Any] = {
        "order": dict(order_row),
        "contacts": [dict(row) for row in contacts],
        "notes": [dict(row) for row in notes],
        "payload": payload,
        "raw_payload": raw_payload,
    }
    return result

def export_orders_csv(args: Mapping[str, str]) -> str:
    ensure_orders_schema()
    where_clause, params = build_admin_orders_filters(args)
    sql = (
        "SELECT source, gateway_order_id, status, currency, amount, created_at, last_status_change "
        f"FROM orders{where_clause} ORDER BY id DESC"
    )
    with open_db() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "source",
        "order_id",
        "status",
        "currency",
        "amount",
        "created_at",
        "last_status_change",
    ])
    for row in rows:
        writer.writerow(
            [
                row["source"] or "",
                row["gateway_order_id"] or "",
                row["status"] or "",
                row["currency"] or "",
                "" if row["amount"] is None else f"{float(row['amount']):.2f}",
                row["created_at"] or "",
                row["last_status_change"] or "",
            ]
        )
    return output.getvalue()


def update_order_status(oid: str, status: Optional[str], note: Optional[str], admin: str) -> bool:
    ensure_orders_schema()
    ensure_order_notes_schema()
    normalized_status = status.strip().lower() if status else ""
    if normalized_status and normalized_status not in ALLOWED_STATUS:
        raise ValueError("status_invalid")
    with open_db() as conn:
        row = conn.execute("SELECT id FROM orders WHERE gateway_order_id=?", (oid,)).fetchone()
        if not row:
            raise LookupError("order_not_found")
        if normalized_status:
            conn.execute(
                "UPDATE orders SET status=?, last_status_change=CURRENT_TIMESTAMP WHERE gateway_order_id=?",
                (normalized_status, oid),
            )
        if note or normalized_status:
            conn.execute(
                "INSERT INTO order_notes (gateway_order_id, admin, status, note) VALUES (?,?,?,?)",
                (oid, admin, normalized_status or None, note),
            )
        conn.commit()
    return True


def save_order_contact(
    order_id: str,
    *,
    name: Optional[str],
    phone: Optional[str],
    address: Optional[str],
    note: Optional[str],
) -> None:
    ensure_orders_schema()
    ensure_contact_schema()
    with open_db() as conn:
        row = conn.execute(
            "SELECT id FROM orders WHERE gateway_order_id=?",
            (order_id,),
        ).fetchone()
        if not row:
            raise LookupError("order_not_found")
        conn.execute(
            "INSERT INTO order_contacts (gateway_order_id, name, phone, address, note) VALUES (?,?,?,?,?)",
            (order_id, name, phone, address, note),
        )


def dashboard_summary(args: Mapping[str, str]) -> Dict[str, object]:
    ensure_orders_schema()
    ensure_inventory_schema()
    where_clause, params = build_admin_orders_filters(
        args,
        force_source="transfer",
        allow_status=False,
        allow_search=False,
    )
    transfer_stats: Dict[str, Dict[str, float]] = {}
    totals = {"orders_30d": 0, "amount_30d": 0.0}
    with open_db() as conn:
        rows = conn.execute(
            f"SELECT status, COUNT(*) as c, COALESCE(SUM(amount),0) as total FROM orders{where_clause} GROUP BY status",
            tuple(params),
        ).fetchall()
        for row in rows:
            transfer_stats[row["status"] or ""] = {
                "count": int(row["c"] or 0),
                "amount": float(row["total"] or 0.0),
            }
        if args.get("from") or args.get("to"):
            total_row = conn.execute(
                f"SELECT COUNT(*) as c, COALESCE(SUM(amount),0) as total FROM orders{where_clause}",
                tuple(params),
            ).fetchone()
        else:
            total_row = conn.execute(
                "SELECT COUNT(*) as c, COALESCE(SUM(amount),0) as total FROM orders "
                "WHERE source='transfer' AND created_at >= datetime('now','-30 days')",
            ).fetchone()
        if total_row:
            totals["orders_30d"] = int(total_row["c"] or 0)
            totals["amount_30d"] = float(total_row["total"] or 0.0)
    low_inventory: List[Dict[str, object]] = []
    threshold = 3
    stocks = inventory_all()
    catalog = current_catalog_index()
    for pid, stock in stocks.items():
        if stock <= threshold:
            info = catalog.get(pid) or {}
            low_inventory.append(
                {
                    "id": pid,
                    "stock": stock,
                    "name": info.get("name") or pid,
                }
            )
    low_inventory.sort(key=lambda item: item["stock"])
    return {
        "transfer": transfer_stats,
        "totals": totals,
        "low_inventory": low_inventory[:20],
    }

def load_order_items(gateway_order_id: str) -> Optional[List[Dict[str, int]]]:
    """Return normalized order items stored for a gateway order (if any)."""
    ensure_orders_schema()
    try:
        with open_db() as conn:
            rows = conn.execute(
                "SELECT data_json FROM orders WHERE gateway_order_id=? ORDER BY id ASC",
                (gateway_order_id,),
            ).fetchall()
    except Exception:
        return None
    for row in rows:
        try:
            data = json.loads(row["data_json"] or '{}')
            items = data.get('items')
            if isinstance(items, list) and items:
                normalized: List[Dict[str, int]] = []
                for entry in items:
                    pid = str(entry.get('id') or entry.get('product_id') or '').strip()
                    if not pid:
                        continue
                    try:
                        qty = int(entry.get('qty') or 1)
                    except Exception:
                        qty = 1
                    normalized.append({'id': pid, 'qty': max(1, qty)})
                if normalized:
                    return normalized
        except Exception:
            continue
    return None


def stock_check(items: List[Dict[str, Any]]) -> Tuple[bool, List[Dict[str, Any]]]:
    """Return (ok, missing) verifying inventory for given items."""
    missing: List[Dict[str, Any]] = []
    for entry in items:
        pid = entry.get('id')
        qty = int(entry.get('qty') or 1)
        have = inventory_get(pid)
        if have is None:
            continue
        if have < qty:
            missing.append({'id': pid, 'want': qty, 'have': have})
    return (len(missing) == 0, missing)


def stock_deduct(items: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    """Atomically deduct inventory for provided items when stock exists."""
    ensure_inventory_schema()
    try:
        with open_db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            for entry in items:
                pid = entry.get('id')
                qty = max(1, int(entry.get('qty') or 1))
                row = conn.execute('SELECT stock FROM inventory WHERE product_id=?', (pid,)).fetchone()
                if not row:
                    continue
                if int(row['stock']) < qty:
                    conn.execute('ROLLBACK')
                    return False, f'stock_insuficiente:{pid}'
            for entry in items:
                pid = entry.get('id')
                qty = max(1, int(entry.get('qty') or 1))
                row = conn.execute('SELECT stock FROM inventory WHERE product_id=?', (pid,)).fetchone()
                if not row:
                    continue
                new_value = max(0, int(row['stock']) - qty)
                conn.execute('UPDATE inventory SET stock=?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?', (new_value, pid))
            conn.execute('COMMIT')
            return True, None
    except Exception as exc:
        try:
            with open_db() as conn:
                conn.execute('ROLLBACK')
        except Exception:
            pass
        return False, str(exc)


def parse_items_from_payload(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], float, str]:
    """Normalize incoming payload into items, total amount and currency."""
    catalog = current_catalog_index()
    items_data = payload.get('items')
    items: List[Dict[str, Any]] = []
    total = 0.0
    currency = 'USD'
    if isinstance(items_data, list) and items_data:
        for entry in items_data:
            pid = str(entry.get('id') or entry.get('product_id') or '').strip()
            if not pid or pid not in catalog:
                raise ValueError(f"Producto inválido: {pid}")
            try:
                qty = int(entry.get('qty') or 1)
            except Exception:
                qty = 1
            qty = max(1, qty)
            product = catalog[pid]
            currency = (product.get('currency') or 'USD').upper()
            price = float(product.get('price_amount'))
            total += price * qty
            items.append({'id': pid, 'name': product.get('name') or pid, 'price': price, 'qty': qty})
    else:
        pid = str(payload.get('product_id') or '').strip()
        if not pid or pid not in catalog:
            raise ValueError('product_id inválido')
        try:
            qty = int(payload.get('qty') or 1)
        except Exception:
            qty = 1
        qty = max(1, qty)
        product = catalog[pid]
        currency = (product.get('currency') or 'USD').upper()
        price = float(product.get('price_amount'))
        total = price * qty
        items = [{'id': pid, 'name': product.get('name') or pid, 'price': price, 'qty': qty}]
    return items, total, currency


