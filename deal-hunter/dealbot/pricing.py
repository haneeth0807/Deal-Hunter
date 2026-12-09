from __future__ import annotations

import re

_NUM = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
_PATTERNS = [
    # ₹799, Rs. 799, Rs799, INR 799, ₹1.5k
    re.compile(r"(?:₹|\brs\.?|\binr)\s*" + _NUM + r"\s*(k\b)?", re.I),
    # 799/-, 799 rs, 799 rupees
    re.compile(_NUM + r"()\s*(?:₹|/-|rs\b|rupees\b)", re.I),
]


def extract_prices(text: str) -> list[float]:
    """Return every rupee amount mentioned in a deal's text (deal price, MRP, coupons...)."""
    prices: list[float] = []
    for pat in _PATTERNS:
        for m in pat.finditer(text or ""):
            try:
                value = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            if m.group(2):  # the "k" suffix
                value *= 1000
            if 0 < value < 10_000_000:
                prices.append(value)
    return prices


def lowest_price(text: str) -> float | None:
    """Lowest amount in the text. Deliberately permissive: if a title says
    'Rs 799 (MRP Rs 2999)' we want 799, and if it's noise the AI step catches it."""
    prices = extract_prices(text)
    return min(prices) if prices else None
