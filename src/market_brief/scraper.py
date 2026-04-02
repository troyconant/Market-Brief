"""Scrape news articles from tradingeconomics.com/stream using Playwright."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup, Tag
from playwright.async_api import async_playwright

from market_brief.models import Article

logger = logging.getLogger(__name__)

STREAM_URL = "https://tradingeconomics.com/stream"

# Candidate CSS selectors for article containers, tried in order.
# The first selector that yields results is used.
CONTAINER_SELECTORS = [
    "table.table tbody tr",
    "div.stream-item",
    "div[class*='stream'] > div",
    "ul.list-group > li",
    ".te-stream-item",
    "article",
    "[class*='news-item']",
    "[class*='article-item']",
]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def _parse_relative_date(text: str, now: datetime) -> datetime | None:
    """Convert relative date strings like '2 hours ago' to UTC datetime."""
    text = text.strip().lower()

    # Absolute date patterns
    for fmt in (
        "%b/%d/%Y %I:%M %p",  # Apr/02/2026 8:30 AM
        "%b %d, %Y %I:%M %p",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%Y %H:%M",
        "%b/%d/%Y",
        "%b %d, %Y",
    ):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    # Relative patterns
    m = re.match(r"(\d+)\s+(second|minute|hour|day|week)s?\s+ago", text)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        deltas = {
            "second": timedelta(seconds=n),
            "minute": timedelta(minutes=n),
            "hour": timedelta(hours=n),
            "day": timedelta(days=n),
            "week": timedelta(weeks=n),
        }
        return now - deltas[unit]

    if "just now" in text or "moment" in text:
        return now

    if "yesterday" in text:
        return now - timedelta(days=1)

    logger.debug("Could not parse date: %r", text)
    return None


def _extract_articles_from_rows(
    rows: list[Tag], now: datetime, cutoff: datetime
) -> list[Article]:
    """Extract articles from a list of BeautifulSoup elements."""
    articles: list[Article] = []

    for row in rows:
        try:
            # --- Title ---
            title_el = (
                row.select_one("a[href]")
                or row.select_one("td:nth-child(2)")
                or row.select_one("h3, h4, h5, .title, [class*='title']")
            )
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            if not title or len(title) < 5:
                continue

            # --- URL ---
            url = None
            link = row.select_one("a[href]")
            if link and link.get("href"):
                href = link["href"]
                if href.startswith("/"):
                    url = f"https://tradingeconomics.com{href}"
                elif href.startswith("http"):
                    url = href

            # --- Date ---
            date_el = row.select_one(
                "time, [datetime], [class*='date'], [class*='time'], "
                "td:last-child, span.date, small"
            )
            date_text = ""
            if date_el:
                date_text = (
                    date_el.get("datetime", "")
                    or date_el.get("title", "")
                    or date_el.get_text(strip=True)
                )
            article_date = _parse_relative_date(date_text, now) if date_text else None

            # Skip articles outside the lookback window
            if article_date and article_date < cutoff:
                continue

            # --- Description ---
            desc_el = row.select_one(
                "p, .description, [class*='desc'], [class*='summary'], "
                "td:nth-child(2), .text"
            )
            description = ""
            if desc_el:
                description = desc_el.get_text(strip=True)
                # Avoid using the title as the description
                if description == title:
                    description = ""

            # --- Category / Country ---
            category = None
            country = None
            for tag in row.select(
                "[class*='category'], [class*='tag'], .badge, "
                "[class*='country'], td:first-child"
            ):
                text = tag.get_text(strip=True)
                if not text or text == title:
                    continue
                if not category:
                    category = text
                elif not country:
                    country = text

            date_str = article_date.isoformat() if article_date else now.isoformat()
            article = Article(
                title=title,
                date=date_str,
                description=description,
                category=category,
                country=country,
                url=url,
            )
            articles.append(article)

        except Exception:
            logger.debug("Failed to parse row: %s", str(row)[:200], exc_info=True)
            continue

    return articles


async def scrape_stream(lookback_hours: int = 24) -> list[Article]:
    """Scrape articles from the Trading Economics stream page.

    Args:
        lookback_hours: Number of hours to look back from now.

    Returns:
        List of Article objects within the lookback window.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=lookback_hours)

    logger.info(
        "Scraping articles from %s (lookback %dh, cutoff %s)",
        STREAM_URL,
        lookback_hours,
        cutoff.isoformat(),
    )

    articles: list[Article] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            ctx = await browser.new_context(
                user_agent=USER_AGENT,
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
            )
            page = await ctx.new_page()

            # Navigate to the stream page
            logger.info("Navigating to %s", STREAM_URL)
            resp = await page.goto(
                STREAM_URL, wait_until="networkidle", timeout=60_000
            )
            if resp and resp.status != 200:
                logger.warning("Page returned status %d", resp.status)

            # Wait for content to appear
            await page.wait_for_timeout(3000)

            # Scroll to load more content until we pass the cutoff
            prev_height = 0
            no_change_count = 0
            max_scrolls = 50

            for scroll_i in range(max_scrolls):
                height = await page.evaluate("document.body.scrollHeight")
                if height == prev_height:
                    no_change_count += 1
                    if no_change_count >= 3:
                        logger.info(
                            "No new content after %d scroll attempts, stopping",
                            no_change_count,
                        )
                        break
                else:
                    no_change_count = 0
                prev_height = height

                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(2000)

                # Check if we've scrolled past the cutoff by sampling the page
                if scroll_i > 0 and scroll_i % 5 == 0:
                    logger.info("Scroll %d, page height: %d", scroll_i, height)

            # Get final HTML
            html = await page.content()
            logger.info("Page HTML length: %d chars", len(html))

            # Debug: save raw HTML
            logger.debug("Raw HTML (first 5000 chars): %s", html[:5000])

            # Parse with BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # Try each selector until we find article containers
            rows: list[Tag] = []
            used_selector = None
            for selector in CONTAINER_SELECTORS:
                found = soup.select(selector)
                if found and len(found) >= 2:
                    rows = found
                    used_selector = selector
                    logger.info(
                        "Using selector %r — found %d elements", selector, len(found)
                    )
                    break

            if not rows:
                # Fallback: try to find any repeated structure
                logger.warning(
                    "No container selector matched. "
                    "Dumping page structure for debugging..."
                )
                _dump_structure(soup)
                return []

            articles = _extract_articles_from_rows(rows, now, cutoff)
            logger.info(
                "Extracted %d articles using selector %r", len(articles), used_selector
            )

        finally:
            await browser.close()

    # Deduplicate by article ID
    seen: set[str] = set()
    unique: list[Article] = []
    for a in articles:
        if a.id not in seen:
            seen.add(a.id)
            unique.append(a)

    logger.info("Returning %d unique articles", len(unique))
    return unique


def _dump_structure(soup: BeautifulSoup) -> None:
    """Log the page's high-level DOM structure to help diagnose selector issues."""
    body = soup.find("body")
    if not body:
        logger.warning("No <body> found in HTML")
        return

    for tag in body.find_all(True, recursive=False):
        classes = tag.get("class", [])
        tag_id = tag.get("id", "")
        child_count = len(tag.find_all(True, recursive=False))
        logger.warning(
            "  <%s id=%r class=%r> — %d direct children",
            tag.name,
            tag_id,
            " ".join(classes) if classes else "",
            child_count,
        )
        # One level deeper for divs with many children
        if child_count > 3:
            for child in tag.find_all(True, recursive=False)[:5]:
                c_classes = child.get("class", [])
                c_id = child.get("id", "")
                logger.warning(
                    "    <%s id=%r class=%r>",
                    child.name,
                    c_id,
                    " ".join(c_classes) if c_classes else "",
                )
