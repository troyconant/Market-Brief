"""Persist scraped articles to JSON files."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from market_brief.models import Article

logger = logging.getLogger(__name__)


def save_articles(articles: list[Article], output_dir: Path) -> Path:
    """Save articles to a dated JSON file, merging with existing data.

    Returns the path of the written file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    filepath = output_dir / f"{today}.json"

    # Merge with existing file if present
    existing: dict[str, dict] = {}
    if filepath.exists():
        try:
            with open(filepath) as f:
                data = json.load(f)
            for item in data.get("articles", []):
                existing[item.get("id", "")] = item
            logger.info("Loaded %d existing articles from %s", len(existing), filepath)
        except (json.JSONDecodeError, KeyError):
            logger.warning("Could not parse existing file %s, overwriting", filepath)

    # Add new articles
    for article in articles:
        existing[article.id] = article.to_dict()

    payload = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "article_count": len(existing),
        "articles": list(existing.values()),
    }

    # Atomic write
    fd, tmp_path = tempfile.mkstemp(
        dir=output_dir, suffix=".tmp", prefix=f"{today}_"
    )
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, filepath)
    except BaseException:
        os.unlink(tmp_path)
        raise

    logger.info("Saved %d articles to %s", len(existing), filepath)
    return filepath
