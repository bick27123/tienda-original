from __future__ import annotations

from typing import Any, Dict

from flask import Blueprint, jsonify, request

from .. import inventory as inventory_utils
from ..db import open_db
from ..security import admin_guard

bp = Blueprint("inventory", __name__)


@bp.get("/api/inventory")
def get_inventory() -> Any:
    pid = request.args.get("id") or request.args.get("product_id")
    if pid:
        stock = inventory_utils.inventory_get(pid)
        return jsonify({"id": inventory_utils.pid_clean(pid), "stock": stock if stock is not None else None})
    return jsonify({"inventory": inventory_utils.inventory_all()})


@bp.post("/api/inventory/set")
def set_inventory() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    data = request.get_json(silent=True) or {}
    pid = str(data.get("id") or data.get("product_id") or "").strip()
    if not pid:
        return jsonify({"error": "product id requerido"}), 400
    try:
        stock = int(data.get("stock"))
    except Exception:
        return jsonify({"error": "stock invalido"}), 400
    inventory_utils.inventory_set(pid, stock)
    return jsonify({"ok": True, "id": pid, "stock": inventory_utils.inventory_get(pid)})


@bp.post("/api/inventory/add")
def add_inventory() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    data = request.get_json(silent=True) or {}
    pid = str(data.get("id") or data.get("product_id") or "").strip()
    if not pid:
        return jsonify({"error": "product id requerido"}), 400
    try:
        delta = int(data.get("delta") or data.get("qty") or data.get("amount") or 0)
    except Exception:
        return jsonify({"error": "delta invalido"}), 400
    new_value = inventory_utils.inventory_add(pid, delta)
    return jsonify({"ok": True, "id": pid, "stock": new_value})


@bp.post("/api/inventory/sub")
def sub_inventory() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    data = request.get_json(silent=True) or {}
    pid = str(data.get("id") or data.get("product_id") or "").strip()
    if not pid:
        return jsonify({"error": "product id requerido"}), 400
    try:
        delta = int(data.get("delta") or data.get("qty") or 0)
    except Exception:
        return jsonify({"error": "delta invalido"}), 400
    new_value = inventory_utils.inventory_add(pid, -abs(delta))
    return jsonify({"ok": True, "id": pid, "stock": new_value})


@bp.post("/api/inventory/fix-keys")
def fix_inventory_keys() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    inventory_utils.ensure_inventory_schema()
    moved: list[Dict[str, str]] = []
    with open_db() as conn:
        rows = conn.execute("SELECT product_id, stock FROM inventory").fetchall()
        for row in rows:
            original = row["product_id"]
            cleaned = inventory_utils.pid_clean(original)
            if cleaned == original:
                continue
            current = conn.execute("SELECT stock FROM inventory WHERE product_id=?", (cleaned,)).fetchone()
            if current:
                conn.execute(
                    "UPDATE inventory SET stock=?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?",
                    (max(0, int(current["stock"]) + int(row["stock"])), cleaned),
                )
                conn.execute("DELETE FROM inventory WHERE product_id=?", (original,))
            else:
                conn.execute(
                    "UPDATE inventory SET product_id=?, updated_at=CURRENT_TIMESTAMP WHERE product_id=?",
                    (cleaned, original),
                )
            moved.append({"from": original, "to": cleaned})
    return jsonify({"ok": True, "moved": moved, "inventory": inventory_utils.inventory_all()})

