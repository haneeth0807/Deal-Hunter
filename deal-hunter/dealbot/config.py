from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .models import WishItem

BASE_DIR = Path(__file__).resolve().parent.parent

# Quick presets so you only need to set LLM_PROVIDER + LLM_API_KEY.
# Model names change often: override with LLM_MODEL if one stops working.
PRESETS = {
    "gemini": {"model": "gemini-2.5-flash-lite"},
    "grok": {"base_url": "https://api.x.ai/v1", "model": "grok-3-mini"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "x-ai/grok-3-mini:free"},
    "openai_compat": {},  # bring your own LLM_BASE_URL + LLM_MODEL
}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    llm_provider: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_seconds_between_calls: float
    max_llm_calls_per_cycle: int
    min_confidence: int
    telegram_token: str
    telegram_chat_id: str
    interval_minutes: int
    max_deal_age_hours: float
    db_path: str
    wishlist_path: Path
    config_path: Path
    send_startup_message: bool

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(BASE_DIR / ".env")
        provider = os.getenv("LLM_PROVIDER", "none").strip().lower()
        preset = PRESETS.get(provider, {})
        api_key = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY", "")
        return cls(
            llm_provider=provider,
            llm_api_key=api_key,
            llm_base_url=os.getenv("LLM_BASE_URL", preset.get("base_url", "")),
            llm_model=os.getenv("LLM_MODEL") or preset.get("model", ""),
            llm_seconds_between_calls=_env_float("LLM_SECONDS_BETWEEN_CALLS", 7.0),
            max_llm_calls_per_cycle=_env_int("MAX_LLM_CALLS_PER_CYCLE", 20),
            min_confidence=_env_int("MIN_CONFIDENCE", 70),
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
            interval_minutes=_env_int("CHECK_INTERVAL_MINUTES", 10),
            max_deal_age_hours=_env_float("MAX_DEAL_AGE_HOURS", 12.0),
            db_path=os.getenv("DB_PATH", str(BASE_DIR / "seen.db")),
            wishlist_path=BASE_DIR / os.getenv("WISHLIST_PATH", "wishlist.yaml"),
            config_path=BASE_DIR / os.getenv("CONFIG_PATH", "config.yaml"),
            send_startup_message=os.getenv("SEND_STARTUP_MESSAGE", "1") not in ("0", "false", "no"),
        )


def load_wishlist(path: Path) -> list[WishItem]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items: list[WishItem] = []
    for raw in data.get("items") or []:
        if not raw.get("name"):
            continue
        if raw.get("enabled", True) is False:
            continue
        images = []
        for img in raw.get("images") or []:
            p = Path(img)
            if not p.is_absolute():
                p = path.parent / p
            images.append(str(p))
        items.append(
            WishItem(
                name=str(raw["name"]).strip(),
                description=str(raw.get("description", "")).strip(),
                max_price=float(raw["max_price"]) if raw.get("max_price") is not None else None,
                keywords=[str(k).strip() for k in raw.get("keywords") or [] if str(k).strip()],
                exclude=[str(k).strip() for k in raw.get("exclude") or [] if str(k).strip()],
                images=images,
                min_confidence=raw.get("min_confidence"),
            )
        )
    return items


def load_sources(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [s for s in data.get("sources") or [] if s.get("enabled", True) is not False]
