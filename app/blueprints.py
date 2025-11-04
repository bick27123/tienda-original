"""Central place to register all Flask blueprints and route groups."""

from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    """Attach every blueprint to the application."""
    from .routes import admin, catalog, inventory, meta, orders, payments, public, telegram, uploads

    app.register_blueprint(public.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(catalog.bp)
    app.register_blueprint(inventory.bp)
    app.register_blueprint(meta.bp)
    app.register_blueprint(orders.bp)
    app.register_blueprint(payments.bp)
    app.register_blueprint(telegram.bp)
    app.register_blueprint(uploads.bp)

