Catalog JSON schema
-------------------

File: data/catalog.json

Structure:

{
  "products": [
    {
      "id": "string (unique)",
      "name": "string",
      "description": "string",
      "price_amount": 0,
      "currency": "USD",
      "category": "string",
      "image": "/assets/path.jpg",
      "images": ["/assets/path1.jpg", "/assets/path2.jpg"],
      "buy_link": "https://..."  // optional: direct hosted checkout link
    }
  ]
}

Notes
- Use relative paths under /assets for local images.
- If both "image" and "images" exist, the grid uses the first of "images".
- If you provide "buy_link", the Comprar button opens that link directly; if not, it uses PayPal/Stripe backend.

Filters supported by GET /api/catalog
- q: text query
- category: exact category match
- limit, offset: pagination


Environment files
-----------------

Place optional configuration files under `data/` (auto‑loaded on server start):

- `paypal.env` with `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, `PAYPAL_ENV`.
- `telegram.env` with `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` for Telegram notifications.
- `app.env` for UI helpers:
  - `WHATSAPP_NUMBER`: phone for WhatsApp links (digits or `+1...`).
  - `BANK_INFO`: free text shown in the Transfer modal (e.g. `Banco Popular · Cuenta 809952328`).

The endpoint `GET /api/meta` exposes a safe subset for the frontend: `whatsapp_number`, `bank_info`.
