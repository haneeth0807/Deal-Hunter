from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Deal:
    id: str
    title: str
    link: str
    source: str
    summary: str = ""
    image_url: str = ""
    published_ts: Optional[float] = None  # unix time, if the feed provides it

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.summary}".strip()


@dataclass
class WishItem:
    name: str
    description: str = ""
    max_price: Optional[float] = None
    keywords: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)  # absolute paths after loading
    min_confidence: Optional[int] = None


@dataclass
class Verdict:
    match: bool
    confidence: int
    reason: str
