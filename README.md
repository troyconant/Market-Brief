# Market-Brief

Scrapes news articles from the [Trading Economics Latest News Stream](https://tradingeconomics.com/stream) and saves them as daily JSON files.

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Install Chromium browser for Playwright
playwright install chromium --with-deps
```

## Usage

```bash
# Run the scraper (collects last 24 hours of articles)
python -m market_brief

# Override settings via environment variables
LOOKBACK_HOURS=12 LOG_LEVEL=DEBUG python -m market_brief
```

Output is saved to `data/YYYY-MM-DD.json`.

## Configuration

Copy `.env.example` to `.env` and adjust:

| Variable | Default | Description |
|---|---|---|
| `LOOKBACK_HOURS` | `24` | Hours of history to scrape |
| `OUTPUT_DIR` | `data` | Directory for JSON output files |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG` for troubleshooting selectors) |

## Cron Setup (Automated Daily Scraping)

To run automatically every weekday at 08:30 SGT (00:30 UTC), before 9am SGT:

```bash
# Edit your crontab
crontab -e

# Add this line (adjust the python path to your environment):
30 0 * * 1-5 cd /path/to/Market-Brief && /usr/bin/python3 -m market_brief >> data/cron.log 2>&1
```

- `30 0 * * 1-5` = 00:30 UTC, Monday–Friday = 08:30 SGT
- Logs are appended to `data/cron.log`

### Verify cron

```bash
crontab -l                       # List current cron jobs
python -m market_brief           # Manual test run
cat data/$(date +%Y-%m-%d).json  # Inspect output
```

## Output Format

Each `data/YYYY-MM-DD.json` contains:

```json
{
  "scraped_at": "2026-04-02T00:30:00+00:00",
  "article_count": 42,
  "articles": [
    {
      "id": "a1b2c3d4e5f6g7h8",
      "title": "US Inflation Rate Rises to 3.2%",
      "date": "2026-04-01T14:30:00+00:00",
      "description": "Annual inflation rate in the US rose to 3.2% in March...",
      "category": "Inflation Rate",
      "country": "United States",
      "url": "https://tradingeconomics.com/united-states/inflation-cpi"
    }
  ]
}
```

## Troubleshooting

If the scraper returns 0 articles, the page structure may have changed. Run with `LOG_LEVEL=DEBUG` to see the raw HTML and DOM structure, then update the CSS selectors in `src/market_brief/scraper.py`.
