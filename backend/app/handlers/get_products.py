"""Lambda handler for GET /products."""

from __future__ import annotations

import json

from app.db import dynamo


def _response(status: int, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handler(event, _context):
    params = event.get("queryStringParameters") or {}
    search_term = params.get("search_term")
    zip_code = params.get("zip_code")

    if not search_term or not zip_code:
        return _response(400, {"error": "search_term and zip_code are required"})

    items = dynamo.query_products_by_search_zip(search_term, zip_code)
    return _response(200, items)

