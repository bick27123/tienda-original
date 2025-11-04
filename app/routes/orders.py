from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, make_response, request, current_app

from ..db import insert_order
from ..orders import (
    dashboard_summary,
    export_orders_csv,
    fetch_orders,
    parse_items_from_payload,
    save_order_contact,
    stock_check,
    stock_deduct,
    update_order_status,
)
from ..security import admin_guard
from ..telegram import notify_inventory, send_message, send_photo
from ..uploads import store_proof_upload
from ..utils import public_base_url

bp = Blueprint("orders", __name__)


@bp.post("/api/order/contact")
def order_contact() -> Any:
    payload = request.get_json(silent=True) or {}
    if not payload:
        payload = request.form.to_dict() if request.form else {}
    order_id = (payload.get("order_id") or payload.get("gateway_order_id") or "").strip()
    if not order_id:
        return make_response(jsonify({"error": "order_id requerido"}), 400)
    name = (payload.get("name") or "").strip() or None
    phone = (payload.get("phone") or "").strip() or None
    address = (payload.get("address") or "").strip() or None
    note = (payload.get("note") or "").strip() or None
    try:
        save_order_contact(order_id, name=name, phone=phone, address=address, note=note)
    except LookupError:
        return make_response(jsonify({"error": "orden no encontrada"}), 404)
    return jsonify({"ok": True})


@bp.get("/api/admin/orders")
def admin_orders() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    try:
        limit = max(1, min(200, int(request.args.get("limit", "50"))))
    except Exception:
        limit = 50
    try:
        offset = max(0, int(request.args.get("offset", "0")))
    except Exception:
        offset = 0
    data = fetch_orders(request.args, limit, offset)
    return jsonify({"orders": data, "limit": limit, "offset": offset})


@bp.get("/api/admin/orders/export")
def admin_orders_export() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    csv_data = export_orders_csv(request.args)
    response = make_response(csv_data)
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=orders_export.csv"
    return response


@bp.post("/api/admin/orders/<oid>/status")
def admin_order_status(oid: str) -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or {}
    status = payload.get("status")
    note = payload.get("note")
    admin = (payload.get("admin") or "").strip() or "dashboard"
    try:
        update_order_status(oid, status, note, admin)
    except ValueError as exc:
        return make_response(jsonify({"error": str(exc) or "status_invalid"}), 400)
    except LookupError:
        return make_response(jsonify({"error": "orden_no_encontrada"}), 404)
    return jsonify({"ok": True, "order_id": oid, "status": (status or None)})


@bp.get("/api/admin/dashboard/summary")
def admin_dashboard_summary() -> Any:
    guard = admin_guard()
    if guard is not None:
        return guard
    data = dashboard_summary(request.args)
    return jsonify(data)


@bp.post("/api/transfer/order")
def transfer_order() -> Any:
    try:
        form = request.form.to_dict() if request.form else {}
        files = request.files
        if not form and request.is_json:
            form = request.get_json(silent=True) or {}
        if isinstance(form.get('items'), str):
            try:
                form['items'] = json.loads(form['items'])
            except Exception:
                pass
        items, total, currency = parse_items_from_payload(form)
        name = (form.get('name') or '').strip()
        phone = (form.get('phone') or '').strip()
        email = (form.get('email') or '').strip()
        address = (form.get('address') or '').strip()
        note = (form.get('note') or '').strip()
        proof_url = None
        proof = files.get('proof') if files else None
        if proof and proof.filename:
            try:
                proof_url = store_proof_upload(proof)
            except Exception as exc:
                return make_response(jsonify({'error': str(exc) or 'proof_invalid'}), 400)
        inventory_items = [{'id': item['id'], 'qty': item.get('qty', 1)} for item in items]
        ok, missing = stock_check(inventory_items)
        if not ok:
            return make_response(jsonify({'error': 'stock_unavailable', 'missing': missing}), 409)
        ok_deduct, err = stock_deduct(inventory_items)
        if not ok_deduct:
            return make_response(jsonify({'error': err or 'stock_error'}), 409)
        gateway_order_id = f"TRF-{os.urandom(3).hex()}"
        data = {
            'type': 'bank_transfer',
            'items': items,
            'customer': {'name': name, 'phone': phone, 'email': email, 'address': address},
            'note': note,
            'proof_url': proof_url,
        }
        insert_order('transfer', gateway_order_id, 'pending', currency, total, data)
        try:
            summary = "\n".join([f"- {it['name']} x{it['qty']} @ {it['price']}" for it in items])
            base_url = public_base_url(request)
            detail_link = f"{base_url}/admin/orders/{gateway_order_id}"
            message = (
                "Nuevo pedido por transferencia\n"
                f"Orden: {gateway_order_id}\n"
                f"Total: {currency} {total:.2f}\n"
                f"Cliente: {name} | Tel: {phone}\n"
                f"Direccion: {address}\n"
                f"Items:\n{summary}\n\n"
                f"Ver detalle: {detail_link}"
            )
            if proof_url and proof_url.startswith('/'):
                root = Path(current_app.config.get('ROOT_PATH', '.'))
                photo_path = root / proof_url.lstrip('/')
                send_photo(message, photo_path)
            else:
                send_message(message)
            try:
                notify_inventory(inventory_items, header='Inventario descontado (Transferencia)')
            except Exception:
                pass
        except Exception:
            pass
        return jsonify({'ok': True, 'order_id': gateway_order_id, 'total': total, 'currency': currency})
    except Exception as exc:
        return make_response(jsonify({'error': str(exc)}), 400)

