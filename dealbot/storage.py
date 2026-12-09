from __future__ import annotations

import sqlite3
import time


class Store:
    """Remembers which deals were already handled so you never get the same alert twice."""

    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY, ts REAL)")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS alerted (deal_id TEXT, item TEXT, ts REAL, PRIMARY KEY (deal_id, item))"
        )
        self.db.commit()

    def seen(self, deal_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE id=?", (deal_id,)).fetchone() is not None

    def mark_seen(self, deal_id: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (deal_id, time.time()))
        self.db.commit()

    def alerted(self, deal_id: str, item: str) -> bool:
        return (
            self.db.execute("SELECT 1 FROM alerted WHERE deal_id=? AND item=?", (deal_id, item)).fetchone()
            is not None
        )

    def mark_alerted(self, deal_id: str, item: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO alerted VALUES (?, ?, ?)", (deal_id, item, time.time()))
        self.db.commit()

    def prune(self, days: int = 30) -> None:
        cutoff = time.time() - days * 86400
        self.db.execute("DELETE FROM seen WHERE ts < ?", (cutoff,))
        self.db.execute("DELETE FROM alerted WHERE ts < ?", (cutoff,))
        self.db.commit()
