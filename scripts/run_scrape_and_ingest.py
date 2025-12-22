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
import json
from importlib import reload
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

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


BACKUP_DIR = REPO_ROOT / "scraper" / "ingest_backups"


def _ensure_backup_dir() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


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


def _chunk_items(items: List[Dict[str, object]], chunk_size: int) -> Iterable[List[Dict[str, object]]]:
    if chunk_size <= 0:
        yield items
        return
    for idx in range(0, len(items), chunk_size):
        yield items[idx : idx + chunk_size]


def _save_backup(filename: str, payload: Dict[str, object]) -> Path:
    _ensure_backup_dir()
    backup_path = BACKUP_DIR / filename
    with backup_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return backup_path


def _post_payload(api_url: str, run_id: str, items: List[Dict[str, object]], session: Optional[requests.Session] = None) -> Dict[str, object]:
    payload = {
        "run_id": run_id,
        "items": items,
    }
    http = session or requests
    resp = http.post(api_url, json=payload, timeout=120)
    if resp.status_code >= 400:
        print("Ingest failed:", resp.status_code, resp.text)
        resp.raise_for_status()
    return resp.json()


def ingest_batches(api_url: str, items: List[Dict[str, object]], batch_size: int, max_retries: int) -> Tuple[int, List[Dict[str, object]]]:
    session = requests.Session()
    overall_run_id = _iso_now()
    total = len(items)
    sent = 0
    failures: List[Dict[str, object]] = []
    for batch_idx, chunk in enumerate(_chunk_items(items, batch_size), start=1):
        batch_run_id = f"{overall_run_id}-batch{batch_idx}"
        attempt = 0
        while True:
            try:
                _post_payload(api_url, batch_run_id, chunk, session)
                sent += len(chunk)
                print(f"  -> Batch {batch_idx}: sent {len(chunk)} items (total {sent}/{total})")
                break
            except requests.RequestException as exc:
                attempt += 1
                if attempt > max_retries:
                    failure_info = {
                        "batch_number": batch_idx,
                        "run_id": batch_run_id,
                        "reason": str(exc),
                        "items": chunk,
                    }
                    failures.append(failure_info)
                    backup_name = f"failed_ingest_{batch_run_id}.json"
                    backup = _save_backup(backup_name, failure_info)
                    print(f"  !! Batch {batch_idx} failed after {max_retries} retries. Saved payload to {backup}.")
                    break
                print(f"  !! Batch {batch_idx} failed (attempt {attempt}/{max_retries}). Retrying...")
    session.close()
    return sent, failures


def main():
    parser = argparse.ArgumentParser(description="Run scraper once and ingest results.")
    parser.add_argument(
        "--api-url",
        required=True,
        help="Full POST endpoint (e.g. https://.../ingest-scrape).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=200,
        help="Number of items to send per request to avoid Lambda timeouts (default: 200).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="How many times to retry a failed batch before writing a local backup (default: 3).",
    )
    args = parser.parse_args()

    print("Starting scrape...")
    items = scrape_once()
    if not items:
        print("No items collected; nothing to send.")
        return

    api_url = args.api_url.rstrip("/")
    run_id = _iso_now()
    # Always save the scraped data for debugging/replays.
    raw_backup_name = f"scrape_{run_id}.json"
    raw_payload = {"run_id": run_id, "items": items}
    raw_backup = _save_backup(raw_backup_name, raw_payload)
    print(f"Saved raw scrape payload to {raw_backup}")

    print(f"Ingesting {len(items)} items to {api_url} ...")
    sent, failures = ingest_batches(api_url, items, batch_size=args.batch_size, max_retries=args.max_retries)
    print(f"Ingest workflow complete. Sent {sent}/{len(items)} items.")
    if failures:
        failures_backup = _save_backup(f"failed_batches_{run_id}.json", {"run_id": run_id, "failures": failures})
        print(f"Failures recorded; see {failures_backup} for details.")
    else:
        print("All batches succeeded.")


if __name__ == "__main__":
    main()
