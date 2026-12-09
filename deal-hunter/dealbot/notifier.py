from __future__ import annotations

import html
import logging
import time
from typing import Optional

import requests

from .models import Deal, Verdict, WishItem

log = logging.getLogger(__name__)


class NotifyError(Exception):
    pass


def format_alert(item: WishItem, deal: Deal, price: Optional[float], verdict: Optional[Verdict]) -> str:
    esc = html.escape
    lines = [f"🔥 <b>Deal for: {esc(item.name)}</b>", "", esc(deal.title[:300])]
    price_line = f"💰 ~₹{price:,.0f}" if price is not None else "💰 price unclear, check the link"
    if item.max_price is not None:
        price_line += f"  (your budget: ₹{item.max_price:,.0f})"
    lines.append(price_line)
    if verdict is not None:
        lines.append(f"🤖 {verdict.confidence}% match: {esc(verdict.reason)}")
    else:
        lines.append("🤖 not AI-checked (keyword + price match only)")
    lines.append(f"📍 {esc(deal.source)}")
    if deal.link:
        lines.append(f"🔗 {esc(deal.link)}")
    lines.append("")
    lines.append("<i>Loot deals die fast. Verify the price on the shop page.</i>")
    return "\n".join(lines)


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def send(self, text: str) -> None:
        for attempt in range(3):
            resp = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
                timeout=20,
            )
            if resp.status_code == 200:
                return
            if resp.status_code == 429 and attempt < 2:
                retry_after = int(resp.headers.get("Retry-After", 5))
                time.sleep(retry_after)
                continue
            raise NotifyError(f"Telegram error {resp.status_code}: {resp.text[:200]}")


class ConsoleNotifier:
    """Used for --dry-run or when Telegram isn't configured yet."""

    configured = True

    def send(self, text: str) -> None:
        print("\n" + "=" * 60)
        print(text)
        print("=" * 60 + "\n")


def get_chat_ids(token: str) -> list[tuple[str, str]]:
    """Helper for first-time setup: message your bot once, then call this."""
    resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20)
    resp.raise_for_status()
    seen: dict[str, str] = {}
    for upd in resp.json().get("result", []):
        msg = upd.get("message") or upd.get("channel_post") or {}
        chat = msg.get("chat") or {}
        if chat.get("id") is not None:
            seen[str(chat["id"])] = chat.get("first_name") or chat.get("title") or chat.get("username") or ""
    return list(seen.items())
