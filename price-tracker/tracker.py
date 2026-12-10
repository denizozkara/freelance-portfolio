"""E-commerce price tracker.

Crawls a product catalogue (default: books.toscrape.com, a sandbox site built
for scraping practice), follows pagination, extracts product data, saves a
dated CSV/JSON snapshot and reports price changes against the previous run.
Optionally pushes the latest snapshot to a Google Sheet.

Usage:
    python tracker.py                         # crawl the whole catalogue
    python tracker.py --max-pages 3           # first 3 listing pages only
    python tracker.py --sheet-id <ID>         # also write to Google Sheets
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

log = logging.getLogger("tracker")

DEFAULT_START_URL = "https://books.toscrape.com/catalogue/page-1.html"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; price-tracker-demo/1.0)"}


@dataclass
class Product:
    title: str
    url: str
    price: float
    currency: str
    rating: int
    in_stock: bool


# ---------------------------------------------------------------- parsing
def parse_price(text: str) -> tuple[float, str]:
    """'£51.77' -> (51.77, '£'). Handles stray encoding characters."""
    cleaned = text.strip().replace("Â", "")
    currency = "".join(ch for ch in cleaned if not (ch.isdigit() or ch in ".,"))
    number = "".join(ch for ch in cleaned if ch.isdigit() or ch == ".")
    return float(number), currency.strip()


def parse_listing(html: str, page_url: str) -> tuple[list[Product], str | None]:
    """Extract products and the next-page URL from one listing page."""
    soup = BeautifulSoup(html, "html.parser")
    products: list[Product] = []
    for card in soup.select("article.product_pod"):
        link = card.select_one("h3 a")
        price_el = card.select_one("p.price_color")
        if link is None or price_el is None:
            log.warning("Skipping malformed product card on %s", page_url)
            continue
        price, currency = parse_price(price_el.get_text())
        rating_el = card.select_one("p.star-rating")
        rating_word = next(
            (c for c in (rating_el.get("class", []) if rating_el else []) if c in RATINGS),
            None,
        )
        stock_el = card.select_one("p.instock.availability")
        products.append(
            Product(
                title=link.get("title") or link.get_text(strip=True),
                url=urljoin(page_url, link["href"]),
                price=price,
                currency=currency,
                rating=RATINGS.get(rating_word, 0),
                in_stock=bool(stock_el and "In stock" in stock_el.get_text()),
            )
        )
    next_el = soup.select_one("li.next a")
    next_url = urljoin(page_url, next_el["href"]) if next_el else None
    return products, next_url


# ---------------------------------------------------------------- crawling
def fetch(session: requests.Session, url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            resp.encoding = resp.encoding or "utf-8"
            return resp.text
        except requests.RequestException as exc:
            if attempt == retries:
                raise
            wait = 2**attempt + random.random()
            log.warning("Fetch failed (%s), retry %d in %.1fs", exc, attempt, wait)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def crawl(start_url: str, max_pages: int | None = None, delay: float = 1.0) -> list[Product]:
    session = requests.Session()
    url: str | None = start_url
    results: list[Product] = []
    pages = 0
    while url and (max_pages is None or pages < max_pages):
        log.info("Fetching %s", url)
        products, url = parse_listing(fetch(session, url), url)
        results.extend(products)
        pages += 1
        if url:
            time.sleep(delay)  # be polite to the server
    log.info("Collected %d products from %d pages", len(results), pages)
    return results


# ---------------------------------------------------------------- output
def save_snapshot(products: list[Product], out_dir: Path, stamp: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"snapshot_{stamp}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Product.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(p) for p in products)
    (out_dir / f"snapshot_{stamp}.json").write_text(
        json.dumps([asdict(p) for p in products], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return csv_path


def load_snapshot(path: Path) -> dict[str, float]:
    with path.open(encoding="utf-8") as fh:
        return {row["url"]: float(row["price"]) for row in csv.DictReader(fh)}


def diff_prices(old: dict[str, float], products: list[Product]) -> list[dict]:
    changes = []
    for p in products:
        before = old.get(p.url)
        if before is not None and abs(before - p.price) > 1e-9:
            changes.append(
                {
                    "title": p.title,
                    "url": p.url,
                    "old_price": before,
                    "new_price": p.price,
                    "change_pct": round((p.price - before) / before * 100, 2),
                }
            )
    return sorted(changes, key=lambda c: c["change_pct"])


def push_to_sheet(products: list[Product], sheet_id: str, creds_file: str) -> None:
    """Write the snapshot to the first worksheet (needs `pip install gspread`)."""
    import gspread  # optional dependency

    client = gspread.service_account(filename=creds_file)
    ws = client.open_by_key(sheet_id).sheet1
    rows = [list(Product.__dataclass_fields__)] + [list(asdict(p).values()) for p in products]
    ws.clear()
    ws.update(rows, "A1")
    log.info("Wrote %d rows to Google Sheet %s", len(products), sheet_id)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start-url", default=DEFAULT_START_URL)
    ap.add_argument("--max-pages", type=int)
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--sheet-id", help="Google Sheet ID to update")
    ap.add_argument("--creds", default="service_account.json", help="Google service account key")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    previous = sorted(args.out.glob("snapshot_*.csv")) if args.out.exists() else []
    products = crawl(args.start_url, args.max_pages, args.delay)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = save_snapshot(products, args.out, stamp)
    log.info("Saved %s", path)

    if previous:
        changes = diff_prices(load_snapshot(previous[-1]), products)
        (args.out / f"changes_{stamp}.json").write_text(json.dumps(changes, indent=2), encoding="utf-8")
        log.info("%d price changes since %s", len(changes), previous[-1].name)
        for c in changes[:10]:
            log.info("  %+.2f%%  %s  (%s -> %s)", c["change_pct"], c["title"], c["old_price"], c["new_price"])

    if args.sheet_id:
        push_to_sheet(products, args.sheet_id, args.creds)


if __name__ == "__main__":
    main()
