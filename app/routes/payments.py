from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, make_response, request

from ..catalog import current_catalog_index
from ..db import insert_order
from ..meta import public_settings
from ..orders import load_order_items, stock_check, stock_deduct
from ..payments import paypal as paypal_service
from ..payments import stripe as stripe_service
from ..telegram import notify_inventory, send_message
from ..utils import public_base_url

bp = Blueprint("payments", __name__)


@bp.post("/api/checkout")
def api_checkout() -> Any:
    payload = request.get_json(silent=True) or {}
    product_id = str(payload.get("product_id") or "").strip()
    if not product_id:
        return make_response(jsonify({"error": "product_id requerido"}), 400)
    catalog = current_catalog_index()
    product = catalog.get(product_id)
    if not product:
        return make_response(jsonify({"error": "Producto no encontrado"}), 404)
    name = product.get("name") or product_id
    currency = (product.get("currency") or "USD").upper()
    try:
        amount_cents = int(round(float(product.get("price_amount")) * 100))
    except Exception:
        return make_response(jsonify({"error": "Precio inválido"}), 400)
    secret_key = os.environ.get("STRIPE_SECRET_KEY") or ""
    base_url = public_base_url(request)
    success_url = f"{base_url}/success?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{base_url}/cancel"
    try:
        session = stripe_service.create_checkout_session(
            secret_key=secret_key,
            product_name=name,
            amount_cents=amount_cents,
            currency=currency,
            success_url=success_url,
            cancel_url=cancel_url,
        )
    except stripe_service.StripeError as exc:
        return make_response(jsonify({"error": str(exc)}), 501)
    except Exception as exc:
        return make_response(jsonify({"error": str(exc)}), 500)
    return jsonify({"url": session.url, "id": session.id})


@bp.get("/success")
def success_page() -> Any:
    html = (
        "<html><body style='font-family:system-ui;background:#0b0b0c;color:#eee'>"
        "<div style='max-width:720px;margin:60px auto;padding:24px;border:1px solid #222;border-radius:12px;background:#111'>"
        "<h2>¡Pago completado!</h2>"
        "<p>Gracias por tu compra. Te contactaremos con los detalles del envío.</p>"
        "<p><a href='/' style='color:#9fd3ff'>Volver a la tienda</a></p>"
        "</div></body></html>"
    )
    return html


@bp.get("/cancel")
def cancel_page() -> Any:
    html = (
        "<html><body style='font-family:system-ui;background:#0b0b0c;color:#eee'>"
        "<div style='max-width:720px;margin:60px auto;padding:24px;border:1px solid #222;border-radius:12px;background:#111'>"
        "<h2>Pago cancelado</h2>"
        "<p>Tu orden fue cancelada. Puedes intentar nuevamente cuando quieras.</p>"
        "<p><a href='/' style='color:#9fd3ff'>Volver a la tienda</a></p>"
        "</div></body></html>"
    )
    return html


@bp.post("/api/pp/create-order")
def paypal_create_order() -> Any:
    try:
        payload = request.get_json(silent=True) or {}
        catalog = current_catalog_index()
        items_in = payload.get("items")
        amount = 0.0
        currency = "USD"
        norm_items: List[Dict[str, Any]]
        norm_items = []
        if isinstance(items_in, list) and items_in:
            for item in items_in:
                pid = str((item.get("id") if isinstance(item, dict) else "") or item.get("product_id") or "").strip()
                if not pid or pid not in catalog:
                    return make_response(jsonify({"error": f"Producto inválido en carrito: {pid}"}), 400)
                try:
                    qty = int(item.get("qty") or 1)
                except Exception:
                    qty = 1
                if qty < 1:
                    qty = 1
                product = catalog[pid]
                currency = (product.get("currency") or "USD").upper()
                norm_items.append({"id": pid, "qty": qty})
                try:
                    amount += float(product.get("price_amount")) * qty
                except Exception:
                    return make_response(jsonify({"error": f"Precio inválido para {pid}"}), 400)
        else:
            product_id = str(payload.get("product_id") or "").strip()
            if not product_id:
                return make_response(jsonify({"error": "product_id requerido"}), 400)
            product = catalog.get(product_id)
            if not product:
                return make_response(jsonify({"error": "Producto no encontrado"}), 404)
            currency = (product.get("currency") or "USD").upper()
            try:
                amount = float(product.get("price_amount"))
            except Exception:
                return make_response(jsonify({"error": "Precio inválido"}), 400)
            norm_items = [{"id": product_id, "qty": 1}]
        base_url = public_base_url(request)
        amount_str = f"{amount:.2f}"
        return_url = f"{base_url}/paypal/return"
        cancel_url = f"{base_url}/paypal/cancel"
        try:
            custom_id = "ids=" + ",".join([f"{item['id']}:{item.get('qty', 1)}" for item in norm_items])
        except Exception:
            custom_id = ""
        ok, missing = stock_check(norm_items)
        if not ok:
            return make_response(jsonify({"error": "stock_unavailable", "missing": missing}), 409)
        description = ""
        if isinstance(items_in, list) and items_in:
            description = f"Carrito T.C.S. ({len(items_in)} items)"
        elif norm_items:
            product_ref = catalog.get(norm_items[0]["id"], {})
            description = product_ref.get("name") or norm_items[0]["id"]
        order = paypal_service.create_order(
            amount=amount_str,
            currency=currency,
            return_url=return_url,
            cancel_url=cancel_url,
            description=description,
            custom_id=custom_id,
        )
        links = order.get("links", []) if isinstance(order, dict) else []
        approve_url = next((link.get("href") for link in links if link.get("rel") == "approve"), None)
        if not approve_url:
            return make_response(jsonify({"error": "No se recibió enlace de aprobación"}), 500)
        return jsonify({"url": approve_url, "id": order.get("id")})
    except paypal_service.PayPalError as exc:
        return make_response(jsonify({"error": str(exc)}), 501)
    except Exception as exc:
        return make_response(jsonify({"error": str(exc)}), 500)


@bp.get("/paypal/return")
def paypal_return() -> Any:
    order_id = request.args.get("token") or request.args.get("orderId")
    if not order_id:
        return make_response("Falta token de PayPal", 400)
    try:
        capture = paypal_service.capture_order(order_id)
    except paypal_service.PayPalError as exc:
        return make_response(f"Error al capturar el pago: {exc}", 500)
    amount, currency = paypal_service.extract_amount_currency(capture)
    status = capture.get("status")
    contact = paypal_service.extract_contact(capture)
    insert_order("paypal", order_id, status or "", currency, amount, capture)
    try:
        buyer = contact.get("name") or ""
        phone = contact.get("phone") or ""
        text = (
            "Nuevo pedido (PayPal)\n"
            f"Orden: {order_id}\n"
            f"Estado: {status}\n"
            f"Total: {(currency or '')} {(amount if amount is not None else '')}\n"
            f"Cliente: {buyer}{(' | Tel: ' + phone) if phone else ''}"
        )
        send_message(text)
    except Exception:
        pass
    try:
        items_list: Optional[List[Dict[str, Any]]] = None
        purchase_units = capture.get("purchase_units") or []
        if purchase_units:
            custom_id = purchase_units[0].get("custom_id") or ""
            if isinstance(custom_id, str) and custom_id.startswith("ids="):
                raw_tokens = custom_id[4:].split(",") if custom_id[4:] else []
                parsed: List[Dict[str, Any]] = []
                for token in raw_tokens:
                    if ":" in token:
                        pid, qty_text = token.split(":", 1)
                        try:
                            qty_val = int(qty_text)
                        except Exception:
                            qty_val = 1
                        parsed.append({"id": pid, "qty": max(1, qty_val)})
                if parsed:
                    items_list = parsed
        if not items_list:
            items_list = load_order_items(order_id)
        if items_list:
            ok_deduct, err = stock_deduct(items_list)
            if ok_deduct:
                notify_inventory(items_list, header="Inventario descontado (PayPal)")
    except Exception:
        pass
    email = contact.get("email") or ""
    fullname = contact.get("name") or ""
    addr_parts = [
        contact.get("address_line_1") or "",
        contact.get("address_line_2") or "",
        contact.get("admin_area_2") or "",
        contact.get("admin_area_1") or "",
        contact.get("postal_code") or "",
        contact.get("country_code") or "",
    ]
    addr_text = " ".join([part for part in addr_parts if part]).strip()
    amount_txt = f"{amount} {currency}" if amount is not None and currency else ""
    html = """
    <html><body style='font-family:system-ui;background:#0b0b0c;color:#eee'>
      <div style='max-width:720px;margin:60px auto;padding:24px;border:1px solid #222;border-radius:12px;background:#111'>
        <h2>Pago completado (PayPal)</h2>
        <p><strong>Orden:</strong> {order_id}</p>
        {f"<p><strong>Total pagado:</strong> {amount_txt}</p>" if amount_txt else ''}
        {f"<p><strong>Cliente:</strong> {fullname} &lt;{email}&gt;</p>" if (fullname or email) else ''}
        {f"<p><strong>Dirección en PayPal:</strong> {addr_text}</p>" if addr_text else ''}
        <hr style='border-color:#222'>
        <h3>Confirmar datos de envío</h3>
        <form method='post' action='/api/order/contact' style='display:grid;gap:8px;'>
          <input type='hidden' name='order_id' value='{order_id}' />
          <input name='name' placeholder='Nombre completo' value='{fullname}' style='background:#0f1419;border:1px solid #2a3340;border-radius:10px;padding:10px;color:#e6e6e6'>
          <input name='phone' placeholder='Teléfono' style='background:#0f1419;border:1px solid #2a3340;border-radius:10px;padding:10px;color:#e6e6e6'>
          <textarea name='address' placeholder='Dirección de envío' rows='3' style='background:#0f1419;border:1px solid #2a3340;border-radius:10px;padding:10px;color:#e6e6e6'>{addr_text}</textarea>
          <textarea name='note' placeholder='Notas (referencias, horario, etc.)' rows='2' style='background:#0f1419;border:1px solid #2a3340;border-radius:10px;padding:10px;color:#e6e6e6'></textarea>
          <div style='display:flex;gap:8px;justify-content:flex-start;'>
            <button type='submit' style='background:#1a1a1a;border:1px solid #2a2a2a;color:#fff;padding:10px 14px;border-radius:12px;cursor:pointer;'>Enviar</button>
            <a href='/' style='color:#9fd3ff;align-self:center'>Volver a la tienda</a>
          </div>
        </form>
      </div>
    </body></html>
    """
    try:
        settings = public_settings()
        whatsapp = (settings.get("whatsapp_number") or "").strip()
        if whatsapp:
            cleaned = whatsapp.lstrip("+").replace(" ", "").replace("-", "")
            link = f"https://wa.me/{cleaned}?text=Hola,%20acabo%20de%20pagar%20por%20PayPal%20({order_id})"
            wa_link_html = f"<p><a href='{link}' target='_blank' style='color:#9fd3ff'>Contactar por WhatsApp</a></p>"
            html = html.replace(
                "<h3>Confirmar datos de envío</h3>",
                wa_link_html + "\n        <h3>Confirmar datos de envío</h3>",
            )
    except Exception:
        pass
    return html


@bp.get("/paypal/cancel")
def paypal_cancel() -> Any:
    html = (
        "<html><body style='font-family:system-ui;background:#0b0b0c;color:#eee'>"
        "<div style='max-width:720px;margin:60px auto;padding:24px;border:1px solid #222;border-radius:12px;background:#111'>"
        "<h2>Pago cancelado (PayPal)</h2>"
        "<p>Tu orden fue cancelada en PayPal. Puedes intentar nuevamente cuando quieras.</p>"
        "<p><a href='/' style='color:#9fd3ff'>Volver a la tienda</a></p>"
        "</div></body></html>"
    )
    return html

