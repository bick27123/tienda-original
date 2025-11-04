"""Stripe checkout helpers."""

from __future__ import annotations

from typing import Any

try:  # Optional dependency
    import stripe  # type: ignore
except Exception:  # pragma: no cover - dependency optional at runtime
    stripe = None  # type: ignore


class StripeError(RuntimeError):
    pass


def create_checkout_session(
    *,
    secret_key: str,
    product_name: str,
    amount_cents: int,
    currency: str,
    success_url: str,
    cancel_url: str,
) -> Any:
    if stripe is None:
        raise StripeError("stripe not installed")
    if not secret_key:
        raise StripeError("STRIPE_SECRET_KEY missing")
    stripe.api_key = secret_key  # type: ignore[attr-defined]
    return stripe.checkout.Session.create(  # type: ignore[attr-defined]
        mode="payment",
        payment_method_types=["card"],
        line_items=[
            {
                "price_data": {
                    "currency": currency,
                    "unit_amount": amount_cents,
                    "product_data": {"name": product_name},
                },
                "quantity": 1,
            }
        ],
        success_url=success_url,
        cancel_url=cancel_url,
    )
