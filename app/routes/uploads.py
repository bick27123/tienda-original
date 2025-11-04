from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Blueprint, abort, current_app, send_from_directory

bp = Blueprint("uploads", __name__)


@bp.get("/uploads/proofs/<path:filename>")
def serve_proof(filename: str) -> Any:
    try:
        upload_dir = Path(current_app.config["UPLOAD_DIR"])
    except KeyError:
        abort(404)
    return send_from_directory(upload_dir, filename)

