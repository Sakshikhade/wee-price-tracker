#!/usr/bin/env python3
"""
Run the Selenium scraper once and push the payload to the Weee backend.
Usage:
  python scripts/run_scrape_and_ingest.py --api-url https://xyz.execute-api.us-west-2.amazonaws.com/ingest-scrape
"""

from __future__ import annotations

import argparse
import os
import sys
from importlib import reload
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import requests

# Allow importing scraper modules.
REPO_ROOT = Path(__file__).resolve().parents[1]
SCRAPER_SRC = REPO_ROOT / "scraper" / "src"
sys.path.insert(0, str(SCRAPER_SRC))

from products_list import DEFAULT_PRODUCTS  # type: ignore
import config as config_module  # type: ignore


def _configure_environment() -> None:
    """Ensure the scraper sees sensible defaults without manual exporting."""
    defaults = {
        "WEEE_BASE_URL": "https://www.sayweee.com/en",
        "SQLITE_DB_PATH": str(REPO_ROOT / "scraper" / "weee_products.db"),
        "HEADLESS": "1",
        "PRODUCTS_TO_SCRAPE": ",".join(DEFAULT_PRODUCTS),
        "WEEE_ZIPCODES": ",".join(config_module.DEFAULT_ZIPCODES),
        "AWS_REGION": "us-west-2",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)


_configure_environment()
config = reload(config_module)
from config import settings  # type: ignore
from parse_products import ProductParser  # type: ignore
from selenium_driver import get_driver, set_weee_location  # type: ignore


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _price_to_float(raw_price: str) -> float | None:
    cleaned = raw_price.replace("$", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def scrape_once() -> List[Dict[str, object]]:
    driver = get_driver(headless=settings.headless)
    parser = ProductParser(driver, settings.base_url)
    scraped: List[Dict[str, object]] = []

    try:
        for zip_code in settings.get_zip_codes():
            set_weee_location(driver, zipcode=zip_code)
            for search_term in settings.get_products():
                products = parser.get_top_product_links(search_term)
                if not products:
                    continue

                for product in products:
                    price_val = _price_to_float(product["price"])
                    if price_val is None:
                        continue  # Skip items without numeric price.

                    scraped.append(
                        {
                            "search_term": search_term,
                            "name": product["name"],
                            "size": product.get("size", "") or "",
                            "seller": product.get("seller", "") or "Snap Store",
                            "zip_code": zip_code,
                            "current_price": price_val,
                            "url": product["url"],
                            "scraped_at": _iso_now(),
                            "raw_price_str": product["price"],
                        }
                    )
    finally:
        driver.quit()

    return scraped


def post_payload(api_url: str, items: List[Dict[str, object]]) -> Dict[str, object]:
    payload = {
        "run_id": _iso_now(),
        "items": items,
    }
    resp = requests.post(api_url, json=payload, timeout=120)
    if resp.status_code >= 400:
        print("Ingest failed:", resp.status_code, resp.text)
        resp.raise_for_status()
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="Run scraper once and ingest results.")
    parser.add_argument(
        "--api-url",
        required=True,
        help="Full POST endpoint (e.g. https://.../ingest-scrape).",
    )
    args = parser.parse_args()

    print("Starting scrape...")
    items = scrape_once()
    if not items:
        print("No items collected; nothing to send.")
        return

    print(f"Ingesting {len(items)} items to {args.api_url} ...")
    result = post_payload(args.api_url.rstrip("/"), items)
    print("Ingest response:", result)


if __name__ == "__main__":
    main()
