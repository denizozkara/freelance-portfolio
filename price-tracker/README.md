# Price Tracker

Crawls a product catalogue, follows pagination and extracts **title, URL, price,
currency, rating and stock status** for every product. Each run saves a dated
CSV + JSON snapshot and compares it with the previous one to list price changes.
Optionally writes the latest data to a Google Sheet.

The default target is [books.toscrape.com](https://books.toscrape.com), a sandbox
site made for scraping practice. Adapting it to another shop means changing the
CSS selectors in `parse_listing()`.

## Run

```bash
pip install -r requirements.txt
python tracker.py --max-pages 3          # quick test: first 3 pages
python tracker.py                        # whole catalogue (50 pages, ~1 000 products)
python tracker.py --sheet-id <SHEET_ID>  # also update Google Sheets (pip install gspread)
```

Output in `data/`:

- `snapshot_<timestamp>.csv` / `.json` — all products
- `changes_<timestamp>.json` — price changes since the last run, biggest drops first

## Features

- Pagination, relative URL handling, malformed-card skipping
- Retries with exponential backoff, configurable delay between requests (`--delay`)
- Price parsing that survives encoding glitches (`Â£51.77` → `51.77`, `£`)
- Run it on a schedule with cron or GitHub Actions to track prices daily

## Tests

```bash
python -m pytest -q tests
```

Tests use a saved HTML fixture, so they run offline.
