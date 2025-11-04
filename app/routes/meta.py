from __future__ import annotations

from flask import Blueprint, jsonify

from ..meta import public_settings

bp = Blueprint("meta", __name__)


@bp.get("/api/meta")
def meta_info():
    return jsonify(public_settings())

