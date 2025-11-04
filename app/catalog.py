"""Catalog utilities: loading, filtering and index helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .config import DATA_DIR

CATALOG_PATH = DATA_DIR / "catalog.json"


BUILTIN_CATALOG = {
    "products": [
        {
            "id": "phone1",
            "category": "Celulares",
            "name": "iPhone 15 Pro 256GB",
            "description": "Pantalla 6.1'' OLED, A17 Pro, 5G",
            "price_amount": 1199,
            "currency": "USD",
            "image": "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?q=80&auto=format&w=1200",
        },
        {
            "id": "phone2",
            "category": "Celulares",
            "name": "Samsung Galaxy S24 Ultra 256GB",
            "description": "6.8'' AMOLED, 200 MP, S Pen",
            "price_amount": 1299,
            "currency": "USD",
            "image": "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?q=80&auto=format&w=1200",
        },
        {
            "id": "anker325",
            "category": "Accesorios",
            "name": "Anker 325 Power Bank (PowerCore 20K) 20000 mAh",
            "description": "PowerIQ + VoltageBoost, 2x USB-A salida, entradas USB-C/Micro-USB (input).",
            "price_amount": 49.99,
            "currency": "USD",
            "image": "assets/anker/01.jpg",
            "images": [
                "assets/anker/01.jpg",
                "assets/anker/02.jpg",
                "assets/anker/03.jpg",
                "assets/anker/04.jpg",
            ],
        },
        {
            "id": "phone4",
            "category": "Celulares",
            "name": "Motorola Edge 40",
            "description": "6.55'' pOLED 144Hz, 50 MP",
            "price_amount": 599,
            "currency": "USD",
            "image": "https://images.unsplash.com/photo-1518770660439-4636190af475?q=80&auto=format&w=1200",
        },
    ]
}


def catalog_path() -> Path:
    return CATALOG_PATH


def load_catalog_dict() -> Dict[str, Any]:
    path = catalog_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("products"), list):
                return data
        except Exception:
            pass
    return BUILTIN_CATALOG


def filter_catalog(
    items: List[Dict[str, Any]],
    q: str,
    category: str,
    limit: int,
    offset: int,
) -> Tuple[List[Dict[str, Any]], int, int]:
    ql = (q or "").strip().lower()
    category = (category or "").strip()

    def ok(product: Dict[str, Any]) -> bool:
        text = f"{product.get('name', '')} {product.get('description', '')}".lower()
        return (not ql or ql in text) and (not category or product.get("category") == category)

    filtered = [p for p in items if ok(p)]
    total = len(filtered)
    if offset < 0:
        offset = 0
    sliced = filtered[offset : offset + limit] if limit and limit > 0 else filtered
    return sliced, total, offset


def current_catalog_index() -> Dict[str, Dict[str, Any]]:
    data = load_catalog_dict()
    items = data.get("products", []) if isinstance(data, dict) else []
    return {p.get("id"): p for p in items if p.get("id")}

