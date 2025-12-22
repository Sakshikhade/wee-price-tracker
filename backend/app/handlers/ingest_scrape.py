"""Lambda handler for POST /ingest-scrape."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from app.db import dynamo

REQUIRED_FIELDS = [
    "search_term",
    "name",
    "size",
    "seller",
    "zip_code",
    "current_price",
    "url",
    "scraped_at",
]


def _response(status: int, body: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _validate_item(item: Dict[str, Any]) -> List[str]:
    missing = []
    for field in REQUIRED_FIELDS:
        if item.get(field) in (None, ""):
            missing.append(field)
    return missing


def handler(event, _context):
    """API Gateway proxy integration entrypoint."""
    try:
        raw_body = event.get("body") or "{}"
        payload = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    items = payload.get("items")
    if not isinstance(items, list):
        return _response(400, {"error": "items must be a list"})

    valid_items: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            return _response(400, {"error": "Each item must be an object"})
        missing = _validate_item(item)
        if missing:
            return _response(400, {"error": f"Missing fields: {', '.join(missing)}"})
        valid_items.append(item)

    if valid_items:
        dynamo.upsert_products(valid_items)
        dynamo.add_price_points(valid_items)

    return _response(200, {"status": "ok", "ingested": len(valid_items)})
