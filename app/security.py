"""Security helpers: admin token validation."""

from __future__ import annotations

import os
from typing import Optional

from flask import Request, current_app, jsonify, make_response, request


def admin_token() -> Optional[str]:
    token = os.environ.get("ADMIN_TOKEN")
    if token:
        return token
    cfg_token = current_app.config.get("ADMIN_TOKEN")
    return str(cfg_token) if cfg_token else None


def admin_ok(req: Request = request) -> bool:
    token = admin_token()
    if not token:
        return True
    given = req.headers.get("X-Admin-Token") or req.args.get("token")
    return given == token


def admin_guard(req: Request = request):
    if admin_ok(req):
        return None
    return make_response(jsonify({"error": "forbidden"}), 403)

