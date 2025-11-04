from __future__ import annotations

from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

from ..catalog import current_catalog_index
from ..inventory import inventory_add, inventory_all, inventory_get, inventory_set, resolve_product_id
from ..telegram import (
    build_actions_keyboard,
    edit_message_text,
    is_owner,
    parse_command_text,
    send_message,
    send_message_markup,
    test_send,
)

bp = Blueprint("telegram", __name__)


@bp.get("/api/telegram/test")
def telegram_test() -> Any:
    text = request.args.get("text") or "Ping desde backend ✅"
    result = test_send(text)
    status = 200 if result.get("ok") else 500
    return jsonify(result), status


@bp.post("/api/telegram/webhook")
def telegram_webhook() -> Any:
    payload = request.get_json(silent=True) or {}
    callback = payload.get("callback_query")
    if callback:
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = str(chat.get("id") or "")
        if not is_owner(chat_id):
            return jsonify({"ok": True})
        data_str = callback.get("data") or ""
        parts = data_str.split(":")
        if len(parts) >= 3 and parts[0] == "inv":
            op, pid = parts[1], parts[2]
            qty = 0
            try:
                if len(parts) >= 4:
                    qty = int(parts[3])
            except Exception:
                qty = 0
            catalog = current_catalog_index()
            name = (catalog.get(pid) or {}).get("name") or pid
            if op == "add" and qty:
                inventory_add(pid, qty)
            elif op == "sub" and qty:
                inventory_add(pid, -abs(qty))
            elif op == "set":
                inventory_set(pid, max(0, qty))
            elif op == "pick":
                keyboard = build_actions_keyboard(pid)
                edit_message_text(chat_id, message.get("message_id"), f"Seleccionado: {name} ({pid})", keyboard)
                return jsonify({"ok": True})
            stock_value = inventory_get(pid)
            keyboard = build_actions_keyboard(pid)
            display = stock_value if stock_value is not None else "∞"
            edit_message_text(chat_id, message.get("message_id"), f"{name} ({pid}) → stock: {display}", keyboard)
        return jsonify({"ok": True})

    message = payload.get("message") or payload.get("edited_message") or {}
    chat = message.get("chat") or {}
    chat_id = str(chat.get("id") or "")
    if not is_owner(chat_id):
        return jsonify({"ok": True})
    text = message.get("text") or ""
    cmd, arg, qty = parse_command_text(text)
    catalog = current_catalog_index()
    response = ""
    if cmd in ("/help", "/ayuda"):
        response = (
            "Comandos:\n"
            "/inv [texto] – ver stock o buscar\n"
            "/set <id|nombre> <n> – fija stock\n"
            "/add <id|nombre> <n> – suma\n"
            "/sub <id|nombre> <n> – descuenta"
        )
    elif cmd in ("/menu",):
        keyboard = {
            "keyboard": [
                [{"text": "/inv"}, {"text": "/help"}],
                [{"text": "/pick <texto>"}],
                [{"text": "/set <id> <n>"}],
                [{"text": "/add <id> <n>"}, {"text": "/sub <id> <n>"}],
            ],
            "resize_keyboard": True,
            "one_time_keyboard": False,
        }
        send_message_markup("Menú rápido: usa los botones o escribe los comandos.", keyboard)
        return jsonify({"ok": True})
    elif cmd in ("/pick",):
        if not arg:
            send_message("Uso: /pick <parte del nombre o id>")
            return jsonify({"ok": True})
        ql = arg.lower().strip()
        matches: List[tuple[str, str]] = []
        for pid, product in catalog.items():
            name = (product.get("name") or "").lower()
            if ql in pid.lower() or ql in name:
                matches.append((pid, product.get("name") or pid))
        if not matches:
            send_message("No encontré productos para esa búsqueda.")
            return jsonify({"ok": True})
        if len(matches) == 1:
            pid, name = matches[0]
            keyboard = build_actions_keyboard(pid)
            send_message_markup(f"Seleccionado: {name} ({pid})", keyboard)
            return jsonify({"ok": True})
        keyboard = {
            "inline_keyboard": [
                [{"text": name[:32], "callback_data": f"inv:pick:{pid}"}] for pid, name in matches[:6]
            ]
        }
        send_message_markup("Elige un producto:", keyboard)
        return jsonify({"ok": True})
    elif cmd in ("/inv", "/stock"):
        if not arg:
            inventory_snapshot = inventory_all()
            if not inventory_snapshot:
                response = "Inventario vacío (∞ para no configurados)"
            else:
                lines = ["Inventario:"] + [f"- {pid}: {qty}" for pid, qty in inventory_snapshot.items()]
                response = "\n".join(lines)
        else:
            pid = resolve_product_id(arg, catalog) or arg
            stock_value = inventory_get(pid)
            product = catalog.get(pid) or {}
            name = product.get("name") or pid
            display = stock_value if stock_value is not None else "∞"
            response = f"{name} ({pid}): {display}"
    elif cmd in ("/set", "/add", "/sub") and arg and isinstance(qty, int):
        pid = resolve_product_id(arg, catalog) or arg
        before = inventory_get(pid)
        if cmd == "/set":
            inventory_set(pid, qty)
        elif cmd == "/add":
            inventory_add(pid, qty)
        else:
            inventory_add(pid, -abs(qty))
        after = inventory_get(pid)
        product = catalog.get(pid) or {}
        name = product.get("name") or pid
        before_disp = before if before is not None else "∞"
        response = f"{name} ({pid}): {before_disp} → {after}"
    else:
        response = "Usa /help para ver comandos."
    send_message(response)
    return jsonify({"ok": True})

