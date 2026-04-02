from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass
class Article:
    title: str
    date: str  # ISO 8601 UTC string
    description: str
    category: str | None = None
    country: str | None = None
    url: str | None = None
    id: str | None = None

    def __post_init__(self):
        if self.id is None:
            raw = f"{self.title}:{self.date}"
            self.id = hashlib.sha256(raw.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return asdict(self)
