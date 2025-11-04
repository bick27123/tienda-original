"""Telegram helper functions (notifications only)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:  # Optional dependency
    import requests  # type: ignore
except Exception:  # pragma: no cover
    requests = None  # type: ignore

from .catalog import current_catalog_index
from .inventory import inventory_get


def config() -> Dict[str, str]:
    return {
        "token": os.environ.get("TELEGRAM_BOT_TOKEN") or "",
        "chat_id": os.environ.get("TELEGRAM_CHAT_ID") or "",
    }


def _api_post(method: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    cfg = config()
    if not (cfg["token"] and requests is not None):
        return None
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/{method}"
        resp = requests.post(url, json=payload, timeout=20)
        if resp.headers.get("content-type", "").startswith("application/json"):
            return resp.json()
        return None
    except Exception:
        return None


def send_message(text: str) -> None:
    cfg = config()
    if not (cfg["token"] and cfg["chat_id"]) or requests is None:
        return
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
        requests.post(url, json={"chat_id": cfg["chat_id"], "text": text}, timeout=12)
    except Exception:
        pass


def send_message_markup(text: str, reply_markup: Optional[Dict[str, Any]] = None) -> None:
    cfg = config()
    if not (cfg["token"] and cfg["chat_id"]) or requests is None:
        return
    payload: Dict[str, Any] = {"chat_id": cfg["chat_id"], "text": text}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
        requests.post(url, json=payload, timeout=12)
    except Exception:
        pass


def send_photo(caption: str, photo_path: Optional[Path]) -> None:
    cfg = config()
    if not (cfg["token"] and cfg["chat_id"]) or requests is None:
        return
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/sendPhoto"
        if photo_path and photo_path.exists():
            with open(photo_path, "rb") as handle:
                requests.post(
                    url,
                    data={"chat_id": cfg["chat_id"], "caption": caption},
                    files={"photo": handle},
                    timeout=18,
                )
        else:
            send_message(caption)
    except Exception:
        pass


def notify_inventory(items: List[Dict[str, Any]], *, header: str = "Inventario actualizado") -> None:
    lines = [header]
    try:
        catalog = current_catalog_index()
        for entry in items:
            pid = entry.get("id")
            qty = entry.get("qty")
            left = inventory_get(pid)
            info = catalog.get(pid) or {}
            name = info.get("name") or pid
            lines.append(
                f"- {name} ({pid}) x{qty} → quedan {left if left is not None else '∞'}"
            )
        send_message("\n".join(lines))
    except Exception:
        pass


def test_send(text: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"ok": False}
    if requests is None:
        out.update(error="requests_not_installed")
        return out
    cfg = config()
    if not cfg["token"]:
        out.update(error="missing_token")
        return out
    if not cfg["chat_id"]:
        out.update(error="missing_chat_id")
        return out
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
        resp = requests.post(url, json={"chat_id": cfg["chat_id"], "text": text}, timeout=20)
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"raw": resp.text}
        out.update(status_code=resp.status_code, response=data)
        out["ok"] = bool(data.get("ok")) if isinstance(data, dict) else resp.status_code < 400
        return out
    except Exception as exc:
        out.update(error=str(exc))
        return out


def is_owner(chat_id: Optional[str]) -> bool:
    cfg = config()
    expected = str(cfg.get('chat_id') or '').strip()
    return bool(expected) and (str(chat_id or '').strip() == expected)


def parse_command_text(text: str) -> Tuple[str, str, Optional[int]]:
    cleaned = (text or '').strip()
    if not cleaned:
        return '', '', None
    parts = cleaned.split()
    cmd = parts[0].lower()
    rest = cleaned[len(parts[0]):].strip()
    qty = None
    try:
        if rest:
            maybe = rest.split()[-1]
            qty = int(maybe)
            rest = rest[: -len(maybe)].strip()
    except Exception:
        qty = None
    return cmd, rest, qty


def build_actions_keyboard(pid: str) -> Dict[str, Any]:
    return {
        'inline_keyboard': [
            [{'text': '-1', 'callback_data': f'inv:sub:{pid}:1'}, {'text': '+1', 'callback_data': f'inv:add:{pid}:1'}],
            [{'text': 'Set 0', 'callback_data': f'inv:set:{pid}:0'}],
            [{'text': 'Ver stock', 'callback_data': f'inv:view:{pid}'}],
        ]
    }


def edit_message_text(chat_id: str, message_id: int, text: str, reply_markup: Optional[Dict[str, Any]] = None) -> None:
    payload: Dict[str, Any] = {'chat_id': chat_id, 'message_id': message_id, 'text': text}
    if reply_markup:
        payload['reply_markup'] = reply_markup
    _api_post('editMessageText', payload)

