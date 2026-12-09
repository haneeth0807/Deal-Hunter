from __future__ import annotations

import re
from typing import Optional

from .models import Deal, WishItem
from .pricing import lowest_price

PRICE_TOLERANCE = 1.10  # allow 10% over budget through the cheap filter; AI/you decide the rest


def _word_in(word: str, text: str) -> bool:
    # whole-word match, tolerant of simple plurals (earbud -> earbuds)
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?:s|es)?(?![a-z0-9])", text) is not None


def _phrase_in(phrase: str, text: str) -> bool:
    words = phrase.lower().split()
    return bool(words) and all(_word_in(w, text) for w in words)


def prefilter(item: WishItem, deal: Deal) -> tuple[bool, Optional[float]]:
    """Cheap, free check before spending an AI call. Returns (passes, detected_price)."""
    text = deal.text.lower()
    price = lowest_price(deal.text)

    if any(_phrase_in(x, text) for x in item.exclude):
        return False, price

    keywords = item.keywords or [item.name]
    if not any(_phrase_in(k, text) for k in keywords):
        return False, price

    if item.max_price is not None and price is not None and price > item.max_price * PRICE_TOLERANCE:
        return False, price

    return True, price
