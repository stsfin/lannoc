"""Server-wide currency setting and formatting helpers."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_common import read_json

DEFAULT_CURRENCY = "EUR"

CURRENCY_SYMBOLS: dict[str, str] = {
    "EUR": "€",
    "USD": "$",
    "GBP": "£",
    "SEK": "kr",
    "NOK": "kr",
    "DKK": "kr",
    "ISK": "kr",
    "CHF": "CHF",
    "CAD": "C$",
    "AUD": "A$",
    "NZD": "NZ$",
    "JPY": "¥",
    "CNY": "¥",
    "PLN": "zł",
    "CZK": "Kč",
    "HUF": "Ft",
    "INR": "₹",
    "KRW": "₩",
    "THB": "฿",
    "BGN": "лв",
    "RSD": "din",
    "UAH": "₴",
    "BRL": "R$",
    "MXN": "MX$",
    "SGD": "S$",
}

_SUFFIX_SYMBOLS = frozenset({"kr", "zł", "Kč", "Ft", "лв", "din", "CHF"})
_CODE_RE = re.compile(r"^[A-Z]{2,6}$")


def normalize_currency(value: Any, default: str = DEFAULT_CURRENCY) -> str:
    s = str(value or "").strip().upper()
    if s in CURRENCY_SYMBOLS:
        return s
    if _CODE_RE.fullmatch(s):
        return s
    return default


def currency_symbol(code: Any) -> str:
    c = normalize_currency(code)
    return CURRENCY_SYMBOLS.get(c, c)


def get_server_currency(data_dir: Path | None = None, saved: dict[str, Any] | None = None) -> str:
    src = saved
    if src is None and data_dir is not None:
        src = read_json(Path(data_dir) / "settings.json", {})
    if not isinstance(src, dict):
        return DEFAULT_CURRENCY
    return normalize_currency(src.get("currency"), DEFAULT_CURRENCY)


def get_server_currency_info(data_dir: Path | None = None, saved: dict[str, Any] | None = None) -> dict[str, str]:
    code = get_server_currency(data_dir=data_dir, saved=saved)
    return {"currency": code, "currencySymbol": currency_symbol(code)}


def format_money(amount: float | int, code: str = DEFAULT_CURRENCY, decimals: int = 0) -> str:
    sym = currency_symbol(code)
    num = f"{float(amount):.{decimals}f}"
    if sym in _SUFFIX_SYMBOLS or len(sym) > 2:
        return f"{num} {sym}"
    return f"{sym}{num}"
