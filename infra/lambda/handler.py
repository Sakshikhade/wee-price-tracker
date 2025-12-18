import json
import os
import boto3
from decimal import Decimal

dynamodb = boto3.resource("dynamodb")
TABLE_NAME = os.environ.get("PRODUCTS_TABLE_NAME")
table = dynamodb.Table(TABLE_NAME)


def lambda_handler(event, context):
    """
    Simple starter handler.
    - GET /health -> {"status": "ok"}
    """

    method = event.get("httpMethod", "GET")
    path = event.get("path", "/")

    if method == "GET" and path.endswith("/health"):
        return _response(200, {"status": "ok", "message": "Weee backend live"})

    return _response(404, {"error": "Route not found", "method": method, "path": path})


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json"
        },
        "body": json.dumps(body, default=_decimal_default),
    }


def _decimal_default(o):
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError

