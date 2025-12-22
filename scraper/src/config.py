"""Central configuration for scraper module."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import List

from products_list import DEFAULT_PRODUCTS

DEFAULT_ZIPCODES = [
    "85282",
    "94588",
    "94134",
    "94134",
    "95050",
    "90012",
    "91748",
    "10001",
    "07306",
    "77036",
]


def _parse_list(value: str | None) -> List[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    base_url: str = os.getenv("WEEE_BASE_URL", "https://www.sayweee.com/en")
    sqlite_db_path: str = os.getenv("SQLITE_DB_PATH", "weee_products.db")
    headless: bool = field(default_factory=lambda: _parse_bool(os.getenv("HEADLESS"), True))
    products_to_scrape: List[str] = field(
        default_factory=lambda: _parse_list(os.getenv("PRODUCTS_TO_SCRAPE"))
    )
    zip_codes: List[str] = field(
        default_factory=lambda: _parse_list(os.getenv("WEEE_ZIPCODES"))
    )
    aws_region: str = os.getenv("AWS_REGION", "us-west-2")
    ddb_products_table: str | None = os.getenv("DDB_PRODUCTS_TABLE")
    ddb_history_table: str | None = os.getenv("DDB_HISTORY_TABLE")

    def get_products(self) -> List[str]:
        return self.products_to_scrape or DEFAULT_PRODUCTS

    def get_zip_codes(self) -> List[str]:
        return self.zip_codes or DEFAULT_ZIPCODES


settings = Settings()
