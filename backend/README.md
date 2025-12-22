# Weee Tracker Backend

Python Lambda handlers and shared logic for the Weee price tracker project.

## Layout

- `app/utils/keys.py` – helpers that build stable DynamoDB keys.
- `app/db/dynamo.py` – DynamoDB access layer (table + GSI access).
- `app/handlers/*.py` – Lambda entrypoints wired to API Gateway.

## Environment

All handlers expect the DynamoDB table name in `WEEE_TABLE_NAME`.

Install dependencies using `pip install -r backend/requirements.txt`.

