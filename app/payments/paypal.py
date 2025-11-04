"""PayPal API helpers used by the Flask routes."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple

try:  # Optional dependency
    import requests  # type: ignore
except Exception:  # pragma: no cover - dependency optional at runtime
    requests = None  # type: ignore


class PayPalError(RuntimeError):
    """Raised when a PayPal API step fails."""


LIVE_ENDPOINT = "https://api-m.paypal.com"
SANDBOX_ENDPOINT = "https://api-m.sandbox.paypal.com"


def api_base() -> str:
    env = (os.environ.get("PAYPAL_ENV") or os.environ.get("PAYPAL_MODE") or "sandbox").lower()
    return LIVE_ENDPOINT if env in {"live", "production", "prod"} else SANDBOX_ENDPOINT


def client_credentials() -> Dict[str, str]:
    return {
        "client_id": os.environ.get("PAYPAL_CLIENT_ID") or "",
        "client_secret": os.environ.get("PAYPAL_CLIENT_SECRET") or "",
    }


def access_token() -> str:
    if requests is None:
        raise PayPalError("requests not installed")
    creds = client_credentials()
    if not creds["client_id"] or not creds["client_secret"]:
        raise PayPalError("PAYPAL_CLIENT_ID / PAYPAL_CLIENT_SECRET missing")
    url = api_base() + "/v1/oauth2/token"
    resp = requests.post(
        url,
        auth=(creds["client_id"], creds["client_secret"]),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json", "Accept-Language": "en_US"},
        timeout=20,
    )
    if resp.status_code >= 400:
        raise PayPalError(f"token error: {resp.status_code} {resp.text}")
    data = resp.json()
    token = data.get("access_token") if isinstance(data, dict) else None
    if not token:
        raise PayPalError("token not returned")
    return str(token)


def create_order(
    *,
    amount: str,
    currency: str,
    return_url: str,
    cancel_url: str,
    description: str = "",
    custom_id: str = "",
) -> Dict[str, Any]:
    if requests is None:
        raise PayPalError("requests not installed")
    token = access_token()
    url = api_base() + "/v2/checkout/orders"
    payload: Dict[str, Any] = {
        "intent": "CAPTURE",
        "purchase_units": [
            {
                "amount": {"currency_code": currency, "value": amount},
            }
        ],
        "application_context": {
            "brand_name": "T.C.S.",
            "shipping_preference": "GET_FROM_FILE",
            "user_action": "PAY_NOW",
            "return_url": return_url,
            "cancel_url": cancel_url,
        },
    }
    if description:
        payload["purchase_units"][0]["description"] = description
    if custom_id:
        payload["purchase_units"][0]["custom_id"] = custom_id[:127]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    if resp.status_code >= 400:
        raise PayPalError(f"create order error: {resp.status_code} {resp.text}")
    return resp.json()


def capture_order(order_id: str) -> Dict[str, Any]:
    if requests is None:
        raise PayPalError("requests not installed")
    token = access_token()
    url = api_base() + f"/v2/checkout/orders/{order_id}/capture"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    resp = requests.post(url, headers=headers, timeout=20)
    if resp.status_code >= 400:
        raise PayPalError(f"capture error: {resp.status_code} {resp.text}")
    return resp.json()


def extract_amount_currency(capture: Dict[str, Any]) -> Tuple[Optional[float], Optional[str]]:
    try:
        units = capture.get("purchase_units") or []
        if units:
            payments = units[0].get("payments") or {}
            caps = payments.get("captures") or []
            if caps:
                amount_data = caps[0].get("amount") or {}
                value = amount_data.get("value")
                currency = amount_data.get("currency_code")
                return (float(value) if value is not None else None, currency)
    except Exception:
        pass
    return (None, None)


def extract_contact(capture: Dict[str, Any]) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {
        "email": None,
        "name": None,
        "phone": None,
        "address_line_1": None,
        "address_line_2": None,
        "admin_area_2": None,  # city
        "admin_area_1": None,  # state
        "postal_code": None,
        "country_code": None,
    }
    try:
        payer = capture.get("payer") or {}
        if payer:
            out["email"] = payer.get("email_address")
            name = payer.get("name") or {}
            given = name.get("given_name") or ""
            surname = name.get("surname") or ""
            out["name"] = (given + " " + surname).strip() or None
            phone = payer.get("phone") or {}
            out["phone"] = (phone.get("phone_number") or {}).get("national_number")
        purchase_units = capture.get("purchase_units") or []
        if purchase_units:
            shipping = purchase_units[0].get("shipping") or {}
            address = shipping.get("address") or {}
            out["address_line_1"] = address.get("address_line_1")
            out["address_line_2"] = address.get("address_line_2")
            out["admin_area_2"] = address.get("admin_area_2")
            out["admin_area_1"] = address.get("admin_area_1")
            out["postal_code"] = address.get("postal_code")
            out["country_code"] = address.get("country_code")
            if not out["name"]:
                out["name"] = (shipping.get("name") or {}).get("full_name")
    except Exception:
        pass
    return out
