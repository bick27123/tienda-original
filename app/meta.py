"""Public-facing metadata helpers."""

from __future__ import annotations

import os
from typing import Dict


def public_settings() -> Dict[str, str]:
    return {
        "whatsapp_number": os.environ.get("WHATSAPP_NUMBER") or "",
        "bank_info": os.environ.get("BANK_INFO") or "",
        "usd_dop_rate": os.environ.get("USD_DOP_RATE") or "",
    }

