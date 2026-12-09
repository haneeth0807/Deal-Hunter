from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

from .config import Settings
from .llm import LLMClient, LLMFatal, LLMTransient
from .matcher import prefilter
from .models import Deal, WishItem
from .notifier import NotifyError, format_alert
from .storage import Store

log = logging.getLogger(__name__)


@dataclass
class CycleStats:
    fetched: int = 0
    new: int = 0
    candidates: int = 0
    llm_calls: int = 0
    alerts: int = 0
    deferred: int = 0
    errors: list[str] = field(default_factory=list)


def run_cycle(
    deals: list[Deal],
    wishlist: list[WishItem],
    cfg: Settings,
    store: Store,
    llm: Optional[LLMClient],
    notifier,
) -> CycleStats:
    stats = CycleStats(fetched=len(deals))
    max_age = cfg.max_deal_age_hours * 3600
    now = time.time()
    llm_blocked = False

    for deal in deals:
        if store.seen(deal.id):
            continue
        stats.new += 1

        # ignore stale posts (e.g. the whole backlog on first run)
        if deal.published_ts and now - deal.published_ts > max_age:
            store.mark_seen(deal.id)
            continue

        fully_processed = True
        for item in wishlist:
            ok, price = prefilter(item, deal)
            if not ok:
                continue
            stats.candidates += 1
            if store.alerted(deal.id, item.name):
                continue

            verdict = None
            if llm is not None:
                if llm_blocked or stats.llm_calls >= cfg.max_llm_calls_per_cycle:
                    fully_processed = False
                    stats.deferred += 1
                    continue
                try:
                    stats.llm_calls += 1
                    verdict = llm.judge(item, deal, price)
                except LLMTransient as exc:
                    log.warning("Pausing AI calls this cycle: %s", exc)
                    llm_blocked = True
                    fully_processed = False
                    stats.deferred += 1
                    continue
                except LLMFatal as exc:
                    log.error("AI config problem (check key/model with --test-llm): %s", exc)
                    stats.errors.append(str(exc))
                    llm_blocked = True
                    fully_processed = False
                    stats.deferred += 1
                    continue
                threshold = item.min_confidence if item.min_confidence is not None else cfg.min_confidence
                log.info(
                    "AI verdict for %r vs %r: match=%s conf=%s (%s)",
                    item.name, deal.title[:60], verdict.match, verdict.confidence, verdict.reason,
                )
                if not verdict.match or verdict.confidence < threshold:
                    continue

            try:
                notifier.send(format_alert(item, deal, price, verdict))
            except NotifyError as exc:
                log.error("Could not send alert: %s", exc)
                stats.errors.append(str(exc))
                fully_processed = False
                continue
            store.mark_alerted(deal.id, item.name)
            stats.alerts += 1

        if fully_processed:
            store.mark_seen(deal.id)

    return stats
