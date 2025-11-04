from __future__ import annotations

from flask import Flask, request

from .config import ROOT, init_app_config


def create_app() -> Flask:
    """Application factory."""
    app = Flask(
        __name__,
        template_folder=str(ROOT / "templates"),
        static_folder=str(ROOT),
        static_url_path="",
    )
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 86400

    init_app_config(app)

    from .blueprints import register_blueprints

    register_blueprints(app)

    @app.after_request
    def _add_static_cache_headers(response):
        try:
            path = request.path or ""
        except Exception:
            return response
        if path.startswith("/assets/") or path.startswith("/uploads/"):
            response.headers.setdefault("Cache-Control", "public, max-age=86400, immutable")
        return response

    return app
