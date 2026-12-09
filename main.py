#!/usr/bin/env python3
"""Deal Hunter entry point.

  python main.py                  run forever, checking every CHECK_INTERVAL_MINUTES
  python main.py --once           one cycle then exit (for cron / GitHub Actions)
  python main.py --dry-run        print alerts to the console instead of Telegram
  python main.py --get-chat-id    find your Telegram chat id (message your bot first)
  python main.py --test-telegram  send a test message
  python main.py --test-llm       check your AI key/model works
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

from dealbot.config import Settings, load_sources, load_wishlist
from dealbot.llm import LLMFatal, LLMTransient, make_llm
from dealbot.models import Deal, WishItem
from dealbot.notifier import ConsoleNotifier, TelegramNotifier, get_chat_ids
from dealbot.pipeline import run_cycle
from dealbot.sources import fetch_all
from dealbot.storage import Store

log = logging.getLogger("dealbot")


def build_notifier(cfg: Settings, dry_run: bool):
    if dry_run:
        return ConsoleNotifier()
    tg = TelegramNotifier(cfg.telegram_token, cfg.telegram_chat_id)
    if not tg.configured:
        log.warning("Telegram not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID); printing alerts to console.")
        return ConsoleNotifier()
    return tg


def cmd_get_chat_id(cfg: Settings) -> int:
    if not cfg.telegram_token:
        print("Set TELEGRAM_BOT_TOKEN in .env first.")
        return 1
    ids = get_chat_ids(cfg.telegram_token)
    if not ids:
        print("No messages found. Open your bot in Telegram, press Start, send 'hi', then run this again.")
        return 1
    for cid, name in ids:
        print(f"chat id: {cid}   ({name})")
    print("Put the right one in .env as TELEGRAM_CHAT_ID")
    return 0


def cmd_test_telegram(cfg: Settings) -> int:
    tg = TelegramNotifier(cfg.telegram_token, cfg.telegram_chat_id)
    if not tg.configured:
        print("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must both be set in .env")
        return 1
    tg.send("✅ Deal Hunter is connected. You'll get deal alerts here.")
    print("Sent. Check Telegram.")
    return 0


def cmd_test_llm(cfg: Settings, wishlist: list[WishItem]) -> int:
    llm = make_llm(cfg)
    if llm is None:
        print("No AI configured. Set LLM_PROVIDER and LLM_API_KEY in .env")
        return 1
    item = wishlist[0] if wishlist else WishItem(name="wireless earbuds", max_price=1500)
    deal = Deal(id="t", title="boAt Airdopes 141 TWS Earbuds @ Rs 799 (MRP Rs 4490)", link="", source="test")
    try:
        v = llm.judge(item, deal, 799)
    except (LLMFatal, LLMTransient) as exc:
        print(f"AI call failed: {exc}")
        return 1
    print(f"AI works. Test verdict for {item.name!r}: match={v.match} confidence={v.confidence} reason={v.reason}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Deal Hunter")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--get-chat-id", action="store_true")
    ap.add_argument("--test-telegram", action="store_true")
    ap.add_argument("--test-llm", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    cfg = Settings.from_env()

    if args.get_chat_id:
        return cmd_get_chat_id(cfg)
    if args.test_telegram:
        return cmd_test_telegram(cfg)

    wishlist = load_wishlist(cfg.wishlist_path)
    if args.test_llm:
        return cmd_test_llm(cfg, wishlist)
    if not wishlist:
        log.error("Your wishlist is empty. Add items to %s", cfg.wishlist_path.name)
        return 1
    sources = load_sources(cfg.config_path)
    if not sources:
        log.error("No sources enabled in %s", cfg.config_path.name)
        return 1

    store = Store(cfg.db_path)
    llm = make_llm(cfg)
    notifier = build_notifier(cfg, args.dry_run)

    log.info(
        "Watching %d item(s) across %d source(s); AI matching: %s",
        len(wishlist), len(sources), f"{cfg.llm_provider}/{cfg.llm_model}" if llm else "off",
    )
    if not args.once and not args.dry_run and cfg.send_startup_message and isinstance(notifier, TelegramNotifier):
        try:
            names = ", ".join(i.name for i in wishlist)
            notifier.send(f"👀 Deal Hunter started. Watching: {names}")
        except Exception as exc:
            log.warning("Startup message failed: %s", exc)

    while True:
        try:
            deals = fetch_all(sources)
            stats = run_cycle(deals, wishlist, cfg, store, llm, notifier)
            store.prune()
            log.info(
                "Cycle done: %d fetched, %d new, %d candidates, %d AI calls, %d alerts, %d deferred",
                stats.fetched, stats.new, stats.candidates, stats.llm_calls, stats.alerts, stats.deferred,
            )
        except KeyboardInterrupt:
            raise
        except Exception:
            log.exception("Cycle crashed; will retry next interval")
        if args.once:
            return 0
        time.sleep(cfg.interval_minutes * 60)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped.")
