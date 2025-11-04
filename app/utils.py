"""Miscellaneous utility helpers."""

from __future__ import annotations

import os

from flask import Request


def public_base_url(req: Request) -> str:
    env_url = os.environ.get("PUBLIC_BASE_URL")
    if env_url:
        return env_url.rstrip('/')
    origin = req.headers.get("Origin") or req.host_url
    return str(origin).rstrip('/')
