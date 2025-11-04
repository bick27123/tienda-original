from __future__ import annotations

from typing import Any

from flask import Blueprint, jsonify, make_response, request

from .. import catalog as catalog_utils
from .. import inventory as inventory_utils

bp = Blueprint("catalog", __name__)


@bp.get("/api/catalog")
def list_catalog() -> Any:
    data = catalog_utils.load_catalog_dict()
    items = data.get("products", []) if isinstance(data, dict) else []
    inventory_utils.attach_stock(items)
    q = request.args.get("q", "")
    category = request.args.get("category", "")
    try:
        limit = int(request.args.get("limit", "0"))
        offset = int(request.args.get("offset", "0"))
    except Exception:
        limit, offset = 0, 0
    sliced, total, off = catalog_utils.filter_catalog(items, q, category, limit, offset)
    return jsonify({"products": sliced, "total": total, "count": len(sliced), "offset": off})


@bp.get("/api/products/<pid>")
def product_detail(pid: str):
    index = catalog_utils.current_catalog_index()
    product = index.get(pid)
    if not product:
        return make_response(jsonify({"error": "Producto no encontrado"}), 404)
    try:
        stock = inventory_utils.inventory_get(pid)
        if stock is not None:
            data = dict(product)
            data["stock"] = stock
            return jsonify(data)
    except Exception:
        pass
    return jsonify(product)

