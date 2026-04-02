"""CLI entry point: python -m market_brief"""

from __future__ import annotations

import asyncio
import logging
import sys

from market_brief.config import LOG_LEVEL, LOOKBACK_HOURS, OUTPUT_DIR
from market_brief.scraper import scrape_stream
from market_brief.storage import save_articles


def main() -> None:
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logger = logging.getLogger("market_brief")

    logger.info("Starting Market Brief scraper (lookback=%dh)", LOOKBACK_HOURS)

    articles = asyncio.run(scrape_stream(lookback_hours=LOOKBACK_HOURS))

    if not articles:
        logger.error("No articles scraped — check logs for selector issues")
        sys.exit(1)

    filepath = save_articles(articles, OUTPUT_DIR)
    logger.info("Done — %d articles saved to %s", len(articles), filepath)


if __name__ == "__main__":
    main()
