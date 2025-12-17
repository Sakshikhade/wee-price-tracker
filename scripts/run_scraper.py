#!/usr/bin/env python3
"""Convenience script for kicking off a scraper test run."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    scraper_src = project_root / "scraper" / "src"
    sys.path.insert(0, str(scraper_src))

    # Limit products for quicker local testing.
    test_products = [
        "Indian Eggplant 2 lb",
        "Maggi Masala instant noodles 9.8 oz",
    ]
    os.environ["PRODUCTS_TO_SCRAPE"] = ",".join(test_products)
    os.environ["SQLITE_DB_PATH"] = str(project_root / "scraper" / "data" / "weee_test.db")

    from scrape_weee import main as run_scraper  # type: ignore

    print("Starting Weee! scraper test run...\n")
    run_scraper()


if __name__ == "__main__":
    main()
