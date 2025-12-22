"""Lambda handler for GET /products/{product_key}/history."""

from __future__ import annotations

import json
import urllib.parse

from app.db import dynamo


def _response(status: int, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handler(event, _context):
    path_params = event.get("pathParameters") or {}
    product_key = path_params.get("product_key")
    if not product_key:
        return _response(400, {"error": "product_key is required"})

    # API Gateway URL-encodes path parameters.
    product_key = urllib.parse.unquote(product_key)

    product, history = dynamo.get_product_with_history(product_key)
    if not product:
        return _response(404, {"error": "product not found"})

    return _response(200, {"product": product, "history": history})

