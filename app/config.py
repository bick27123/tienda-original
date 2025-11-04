"""Application configuration helpers and shared constants."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
UPLOAD_DIR = ROOT / "uploads" / "proofs"
ENV_FILES: Iterable[str] = ("paypal.env", "telegram.env", "app.env")


def _load_env_from_file(name: str) -> None:
    """Populate os.environ with values from data/<name> if not already set."""
    env_path = DATA_DIR / name
    if not env_path.exists():
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
            elif ":" in line:
                key, value = line.split(":", 1)
            else:
                continue
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and os.environ.get(key) is None:
                os.environ[key] = value
    except Exception:
        # Swallow errors to avoid breaking the app if a file is malformed.
        pass


def init_app_config(app: Flask) -> None:
    """Apply filesystem setup, load .env files and derive runtime defaults."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    for fname in ENV_FILES:
        _load_env_from_file(fname)

    app.config.setdefault("ROOT_PATH", str(ROOT))
    app.config.setdefault("DATA_DIR", str(DATA_DIR))
    app.config.setdefault("UPLOAD_DIR", str(UPLOAD_DIR))
    app.config.setdefault("PROOF_MAX_BYTES", int(os.environ.get("PROOF_MAX_BYTES", str(4 * 1024 * 1024))))
    app.config.setdefault("PROOF_MAX_DIM", int(os.environ.get("PROOF_MAX_DIM", "1600")))
    app.config.setdefault("PROOF_WEBP_QUALITY", int(os.environ.get("PROOF_WEBP_QUALITY", "82")))

    token = os.environ.get("ADMIN_TOKEN")
    if token:
        app.config.setdefault("ADMIN_TOKEN", token)
