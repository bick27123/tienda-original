from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from flask import Blueprint, make_response, render_template, request

from ..catalog import load_catalog_dict
from ..inventory import inventory_all
from ..meta import public_settings
from ..orders import fetch_order_detail, fetch_recent_orders
from ..security import admin_ok

bp = Blueprint("admin_ui", __name__)


def _admin_guard_html():
    if admin_ok():
        return None
    return make_response("<h3 style='font-family:system-ui'>403 - Forbidden</h3>", 403)


@bp.get("/admin/dashboard")
def dashboard() -> Any:
    guard = _admin_guard_html()
    if guard is not None:
        return guard
    token = request.args.get("token") or ""
    return render_template("admin_dashboard.html", token=token)


@bp.get("/admin/orders")
def orders_list() -> Any:
    guard = _admin_guard_html()
    if guard is not None:
        return guard
    token = request.args.get("token") or ""
    orders = fetch_recent_orders()
    whatsapp_link: Optional[str] = None
    number = (public_settings().get("whatsapp_number") or "").strip()
    if number:
        cleaned = number.lstrip("+").replace(" ", "").replace("-", "")
        msg = "Hola, soporte T.C.S."
        whatsapp_link = f"https://wa.me/{cleaned}?text={quote(msg)}"
    token_suffix = f"?token={token}" if token else ""
    return render_template(
        "admin_orders.html",
        orders=orders,
        token=token,
        token_query=token_suffix,
        whatsapp_link=whatsapp_link,
        inventory_link="/admin/inventory" + token_suffix,
    )


@bp.get("/admin/orders/<oid>")
def order_detail(oid: str) -> Any:
    guard = _admin_guard_html()
    if guard is not None:
        return guard
    detail = fetch_order_detail(oid)
    if not detail:
        return make_response("<h3 style='font-family:system-ui'>404 - Orden no encontrada</h3>", 404)
    order = detail["order"]
    payload: Dict[str, Any] = detail["payload"]
    raw_payload = detail["raw_payload"]
    try:
        pretty_payload = json.dumps(payload, ensure_ascii=False, indent=2) if payload else (raw_payload or "")
    except Exception:
        pretty_payload = raw_payload or ""
    if not pretty_payload:
        pretty_payload = "{}"
    contacts = list(detail["contacts"])
    if not contacts:
        customer_entry = payload.get("customer")
        customer = customer_entry if isinstance(customer_entry, dict) else {}
        note_value = payload.get("note")
        note_text = note_value if isinstance(note_value, str) else ""
        has_customer = any(str(customer.get(key) or "").strip() for key in ("name", "phone", "address"))
        if has_customer or note_text.strip():
            contacts.append(
                {
                    "created_at": order.get("created_at"),
                    "name": customer.get("name"),
                    "phone": customer.get("phone"),
                    "address": customer.get("address"),
                    "note": note_text,
                }
            )
    proof_url = ""
    candidate = payload.get("proof_url")
    if isinstance(candidate, str):
        url = candidate.strip()
        if url.startswith("/") or url.startswith("http://") or url.startswith("https://"):
            proof_url = url
    whatsapp_link: Optional[str] = None
    number = (public_settings().get("whatsapp_number") or "").strip()
    if number:
        cleaned = number.lstrip("+").replace(" ", "").replace("-", "")
        msg = f"Hola, sobre la orden {order.get('gateway_order_id') or ''}"
        whatsapp_link = f"https://wa.me/{cleaned}?text={quote(msg)}"
    token = request.args.get("token") or ""
    token_suffix = f"?token={token}" if token else ""
    return render_template(
        "admin_order_detail.html",
        order=order,
        contacts=contacts,
        notes=detail["notes"],
        proof_url=proof_url,
        pretty_payload=pretty_payload,
        token=token,
        back_link="/admin/orders" + token_suffix,
        whatsapp_link=whatsapp_link,
    )


@bp.get("/admin/inventory")
def inventory_view() -> Any:
    guard = _admin_guard_html()
    if guard is not None:
        return guard
    token = request.args.get("token") or ""
    token_suffix = f"?token={token}" if token else ""
    data = load_catalog_dict()
    products = data.get("products") if isinstance(data, dict) else []
    stocks = inventory_all()
    rows: List[Dict[str, Any]] = []
    if isinstance(products, list):
        for item in products:
            if not isinstance(item, dict):
                continue
            pid = item.get("id")
            if not pid:
                continue
            rows.append(
                {
                    "id": pid,
                    "name": item.get("name") or pid,
                    "stock": stocks.get(pid),
                }
            )
    rows.sort(key=lambda row: str(row.get("name") or row.get("id") or ""))
    return render_template(
        "admin_inventory.html",
        products=rows,
        token=token,
        token_suffix=token_suffix,
        orders_link="/admin/orders" + token_suffix,
        admin_home="/admin/dashboard" + token_suffix,
    )
