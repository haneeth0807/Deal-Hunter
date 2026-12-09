from __future__ import annotations

import hashlib
import logging
import re
import time
from calendar import timegm
from urllib.parse import urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from .models import Deal

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
}
TIMEOUT = 20


def _deal_id(source: str, link: str, title: str) -> str:
    return hashlib.sha1(f"{source}|{link or title}".encode("utf-8")).hexdigest()


def _clean_html(html: str) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(html or "", "html.parser").get_text(" ")).strip()


def fetch_rss(src: dict, session: requests.Session) -> list[Deal]:
    resp = session.get(src["url"], headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    deals: list[Deal] = []
    for e in feed.entries:
        title = _clean_html(e.get("title", ""))
        link = e.get("link", "")
        raw_summary = e.get("summary", "") or ""
        if not raw_summary and e.get("content"):
            raw_summary = e["content"][0].get("value", "")
        image = ""
        if e.get("media_thumbnail"):
            image = e["media_thumbnail"][0].get("url", "")
        elif e.get("media_content"):
            image = e["media_content"][0].get("url", "")
        else:
            img = BeautifulSoup(raw_summary, "html.parser").find("img")
            if img and img.get("src"):
                image = img["src"]
        ts = None
        for key in ("published_parsed", "updated_parsed"):
            if e.get(key):
                ts = float(timegm(e[key]))
                break
        deals.append(
            Deal(
                id=_deal_id(src["name"], link, title),
                title=title,
                link=link,
                source=src["name"],
                summary=_clean_html(raw_summary)[:1000],
                image_url=image,
                published_ts=ts,
            )
        )
    return deals


def fetch_telegram_channel(src: dict, session: requests.Session) -> list[Deal]:
    """Reads the public web preview of a Telegram channel (https://t.me/s/<channel>)."""
    channel = src["channel"].lstrip("@")
    resp = session.get(f"https://t.me/s/{channel}", headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    deals: list[Deal] = []
    for msg in soup.select("div.tgme_widget_message"):
        text_el = msg.select_one("div.tgme_widget_message_text")
        if not text_el:
            continue
        text = re.sub(r"\s+", " ", text_el.get_text(" ")).strip()
        permalink = ""
        date_a = msg.select_one("a.tgme_widget_message_date")
        if date_a and date_a.get("href"):
            permalink = date_a["href"]
        # prefer the first outbound shop link inside the message
        link = permalink
        for a in text_el.find_all("a", href=True):
            host = urlparse(a["href"]).netloc
            if host and "t.me" not in host:
                link = a["href"]
                break
        ts = None
        time_el = msg.select_one("time[datetime]")
        if time_el:
            try:
                from datetime import datetime

                ts = datetime.fromisoformat(time_el["datetime"]).timestamp()
            except ValueError:
                pass
        deals.append(
            Deal(
                id=_deal_id(src["name"], permalink or link, text[:80]),
                title=text[:200],
                link=link,
                source=src["name"],
                summary=text[:1000],
                published_ts=ts,
            )
        )
    return deals


FETCHERS = {"rss": fetch_rss, "atom": fetch_rss, "telegram": fetch_telegram_channel}


def fetch_all(sources: list[dict]) -> list[Deal]:
    session = requests.Session()
    deals: list[Deal] = []
    for src in sources:
        fetcher = FETCHERS.get(src.get("type", "rss"))
        if not fetcher:
            log.warning("Unknown source type %r for %s", src.get("type"), src.get("name"))
            continue
        try:
            got = fetcher(src, session)
            log.info("Fetched %d deals from %s", len(got), src["name"])
            deals.extend(got)
        except Exception as exc:  # one broken source must not stop the others
            log.warning("Source %s failed: %s", src.get("name"), exc)
        time.sleep(1)  # be polite
    return deals
