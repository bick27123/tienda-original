from __future__ import annotations

from pathlib import Path

from flask import Blueprint, current_app, send_from_directory

bp = Blueprint("public", __name__)


@bp.get("/")
def root() -> object:
    root_path = Path(current_app.config.get("ROOT_PATH", "."))
    return send_from_directory(root_path, "preview_catalog.html")

