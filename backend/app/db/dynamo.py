"""DynamoDB access layer for the Weee tracker backend."""

from __future__ import annotations

import os
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Tuple

import boto3
from boto3.dynamodb.conditions import Key

from app.utils.keys import make_product_key, make_search_zip

_TABLE_NAME = os.environ.get("WEEE_TABLE_NAME")
if not _TABLE_NAME:
    raise RuntimeError("WEEE_TABLE_NAME environment variable must be set")

_dynamodb = boto3.resource("dynamodb")
_table = _dynamodb.Table(_TABLE_NAME)


def _decimalize(value: Any) -> Any:
    """Convert JSON-ready numbers into Decimal for DynamoDB writes."""
    if isinstance(value, float) or isinstance(value, int):
        return Decimal(str(value))
    return value


def _normalize_item_for_response(item: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively convert Decimal to native Python numbers for JSON serialization."""
    normalized: Dict[str, Any] = {}
    for key, value in item.items():
        normalized[key] = _decimal_to_native(value)
    return normalized


def _decimal_to_native(value: Any) -> Any:
    if isinstance(value, list):
        return [_decimal_to_native(v) for v in value]
    if isinstance(value, dict):
        return {k: _decimal_to_native(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    return value


def _build_product_item(item: Dict[str, Any]) -> Dict[str, Any]:
    product_key = make_product_key(
        item["name"], item["size"], item["seller"], item["zip_code"]
    )
    search_zip = make_search_zip(item["search_term"], item["zip_code"])
    now = item.get("last_checked") or item.get("scraped_at") or datetime.utcnow().isoformat()
    dynamo_item = {
        "PK": product_key,
        "SK": "PRODUCT",
        "item_type": "PRODUCT",
        "search_term": item["search_term"],
        "name": item["name"],
        "size": item["size"],
        "seller": item["seller"],
        "zip_code": item["zip_code"],
        "current_price": _decimalize(item["current_price"]),
        "raw_price_str": item.get("raw_price_str"),
        "url": item["url"],
        "last_checked": now,
        "search_zip": search_zip,  # GSI1_SearchZip partition key.
        "name_norm": item["name"].lower(),  # Used as GSI1_SearchZip sort key.
    }
    return {k: v for k, v in dynamo_item.items() if v is not None}


def _build_price_item(item: Dict[str, Any]) -> Dict[str, Any]:
    product_key = make_product_key(
        item["name"], item["size"], item["seller"], item["zip_code"]
    )
    scraped_at = item["scraped_at"]
    price_item = {
        "PK": product_key,
        "SK": f"PRICE#{scraped_at}",  # Sortable SK keeps history ordered by timestamp.
        "item_type": "PRICE",
        "price": _decimalize(item["current_price"]),
        "raw_price_str": item.get("raw_price_str"),
        "scraped_at": scraped_at,
        "name": item["name"],
        "size": item["size"],
        "seller": item["seller"],
        "zip_code": item["zip_code"],
    }
    return {k: v for k, v in price_item.items() if v is not None}


def upsert_products(items: Iterable[Dict[str, Any]]) -> None:
    """Persist PRODUCT snapshots in batches to reduce request overhead."""
    items = list(items)
    if not items:
        return
    with _table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=_build_product_item(item))


def add_price_points(items: Iterable[Dict[str, Any]]) -> None:
    """Append PRICE history rows in batches."""
    items = list(items)
    if not items:
        return
    with _table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=_build_price_item(item))


def upsert_product(item: Dict[str, Any]) -> None:
    """Backward-compatible single upsert."""
    upsert_products([item])


def add_price_point(item: Dict[str, Any]) -> None:
    """Backward-compatible single price append."""
    add_price_points([item])


def query_products_by_search_zip(search_term: str, zip_code: str) -> List[Dict[str, Any]]:
    """Query all PRODUCT items for a search term + zip via the GSI."""
    search_zip = make_search_zip(search_term, zip_code)
    items: List[Dict[str, Any]] = []
    exclusive_start_key = None

    while True:
        kwargs = {
            "IndexName": "GSI1_SearchZip",
            "KeyConditionExpression": Key("search_zip").eq(search_zip),
        }
        if exclusive_start_key:
            kwargs["ExclusiveStartKey"] = exclusive_start_key
        # Paginate to return the full result set for the search query.
        response = _table.query(**kwargs)
        items.extend(response.get("Items", []))
        exclusive_start_key = response.get("LastEvaluatedKey")
        if not exclusive_start_key:
            break
    return [_normalize_item_for_response(item) for item in items]


def get_product_with_history(product_key: str) -> Tuple[Dict[str, Any] | None, List[Dict[str, Any]]]:
    """Fetch a PRODUCT and all of its PRICE history."""
    response = _table.query(KeyConditionExpression=Key("PK").eq(product_key))
    items = response.get("Items", [])

    product = None
    history: List[Dict[str, Any]] = []

    for item in items:
        normalized = _normalize_item_for_response(item)
        if normalized.get("item_type") == "PRODUCT":
            product = normalized
        elif normalized.get("item_type") == "PRICE":
            history.append(normalized)

    history.sort(key=lambda h: h.get("scraped_at") or "")
    return product, history
