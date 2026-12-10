from pathlib import Path

import tracker

FIXTURE = Path(__file__).parent / "fixtures" / "page-1.html"
PAGE_URL = "https://books.toscrape.com/catalogue/page-1.html"


def test_parse_price_strips_encoding_noise():
    assert tracker.parse_price("Â£51.77") == (51.77, "£")


def test_parse_listing_extracts_products_and_next_page():
    products, next_url = tracker.parse_listing(FIXTURE.read_text(encoding="utf-8"), PAGE_URL)
    assert len(products) == 2  # malformed card skipped
    first, second = products
    assert first.title == "A Light in the Attic"
    assert first.url == "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    assert (first.price, first.rating, first.in_stock) == (51.77, 3, True)
    assert (second.rating, second.in_stock) == (1, False)
    assert next_url == "https://books.toscrape.com/catalogue/page-2.html"


def test_snapshot_roundtrip_and_diff(tmp_path):
    products, _ = tracker.parse_listing(FIXTURE.read_text(encoding="utf-8"), PAGE_URL)
    path = tracker.save_snapshot(products, tmp_path, "t0")
    old = tracker.load_snapshot(path)
    products[0].price = 41.42
    changes = tracker.diff_prices(old, products)
    assert len(changes) == 1
    assert changes[0]["change_pct"] == -19.99
