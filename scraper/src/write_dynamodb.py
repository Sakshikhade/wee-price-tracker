"""Helper functions for writing scraped data to DynamoDB."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, Iterable

from config import settings

try:
    import boto3
except ImportError:  # pragma: no cover - boto3 not available locally
    boto3 = None

logger = logging.getLogger(__name__)


def _get_table(table_name: str | None):
    if not table_name:
        logger.debug("No DynamoDB table configured; skipping write.")
        return None
    if boto3 is None:
        logger.warning("boto3 not available. DynamoDB writes are skipped.")
        return None
    resource = boto3.resource("dynamodb", region_name=settings.aws_region)
    return resource.Table(table_name)


def save_products_ddb(products: Iterable[Dict[str, str]]) -> None:
    """Persist the current snapshot of products into the products table."""
    table = _get_table(settings.ddb_products_table)
    if table is None:
        return

    with table.batch_writer() as batch:
        for product in products:
            batch.put_item(
                Item={
                    "product_id": product["url"],
                    "product_name": product["name"],
                    "product_size": product.get("size", ""),
                    "zip_code": product.get("zip_code", ""),
                    "seller": product.get("seller", ""),
                    "url": product["url"],
                    "current_price": product["price"],
                    "last_seen_at": datetime.utcnow().isoformat(),
                    "search_term": product["search_term"],
                }
            )


def save_prices_ddb(products: Iterable[Dict[str, str]]) -> None:
    """Append entries into the price history table."""
    table = _get_table(settings.ddb_history_table)
    if table is None:
        return

    timestamp = datetime.utcnow().isoformat()
    with table.batch_writer() as batch:
        for product in products:
            batch.put_item(
                Item={
                    "product_id": product["url"],
                    "timestamp": timestamp,
                    "product_name": product["name"],
                    "product_size": product.get("size", ""),
                    "zip_code": product.get("zip_code", ""),
                    "seller": product.get("seller", ""),
                    "current_price": product["price"],
                    "url": product["url"],
                }
            )
