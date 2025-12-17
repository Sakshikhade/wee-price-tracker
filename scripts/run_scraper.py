#!/usr/bin/env python3
"""Convenience script for kicking off a scraper test run."""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    scraper_src = project_root / "scraper" / "src"
    sys.path.insert(0, str(scraper_src))

    from scrape_weee import main as run_scraper  # type: ignore

    print("Starting Weee! scraper test run...\n")
    run_scraper()


if __name__ == "__main__":
    main()
