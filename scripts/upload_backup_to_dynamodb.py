#!/usr/bin/env python3
"""
Replay a scraper backup JSON payload to the ingest API.

This is useful when you have a backup under scraper/ingest_backups and want to push it
through the same API that `scripts/run_scrape_and_ingest.py` targets.

Example:
    python scripts/upload_backup_to_dynamodb.py scraper/ingest_backups/scrape_2025-12-22T06:22:41.130798Z.json --api-url https://xyz.execute-api.us-west-2.amazonaws.com/ingest-scrape
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

try:
    import requests
except ModuleNotFoundError:
    print("The 'requests' package is required. Install it (e.g. pip install requests) and retry.")
    sys.exit(1)


def _chunked(items: Sequence[Dict[str, Any]], size: int) -> Iterable[List[Dict[str, Any]]]:
    if size <= 0:
        yield list(items)
        return
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_backup(path: Path) -> Tuple[str, List[Dict[str, Any]]]:
    if not path.exists():
        raise FileNotFoundError(f"No such backup file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    items = data.get("items")
    if not isinstance(items, list):
        raise ValueError("Backup file missing 'items' list")
    normalized: List[Dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Item at index {idx} is not an object")
        normalized.append(item)
    run_id = str(data.get("run_id") or f"replay-{_iso_now()}")
    return run_id, normalized


def _post_payload(api_url: str, run_id: str, items: List[Dict[str, Any]], session: requests.Session) -> None:
    payload = {"run_id": run_id, "items": items}
    resp = session.post(api_url, json=payload, timeout=120)
    if resp.status_code >= 400:
        raise requests.RequestException(
            f"HTTP {resp.status_code}: {resp.text}",
            response=resp,
        )


def _ingest_batches(
    api_url: str, base_run_id: str, items: List[Dict[str, Any]], batch_size: int, max_retries: int
) -> Tuple[int, List[Dict[str, Any]]]:
    session = requests.Session()
    total = len(items)
    sent = 0
    failures: List[Dict[str, Any]] = []
    for batch_idx, chunk in enumerate(_chunked(items, batch_size), start=1):
        batch_run_id = f"{base_run_id}-batch{batch_idx}"
        attempt = 0
        while True:
            attempt += 1
            try:
                _post_payload(api_url, batch_run_id, chunk, session)
                sent += len(chunk)
                print(f"Batch {batch_idx}: sent {len(chunk)} items (total {sent}/{total})")
                break
            except requests.RequestException as exc:
                if attempt > max_retries:
                    failure = {
                        "batch_number": batch_idx,
                        "run_id": batch_run_id,
                        "reason": str(exc),
                        "items": chunk,
                    }
                    failures.append(failure)
                    print(f"Batch {batch_idx} failed permanently: {exc}")
                    break
                print(f"Batch {batch_idx} failed (attempt {attempt}/{max_retries}); retrying ...")
    return sent, failures


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay a backup via the ingest API.")
    parser.add_argument("backup_file", type=Path, help="Path to the scrape backup JSON file.")
    parser.add_argument("--api-url", required=True, help="Ingest API endpoint (e.g. https://.../ingest-scrape).")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Number of items to send per API call (default: 200).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="How many times to retry a failed batch before giving up (default: 3).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse the backup and print stats without hitting the API.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    base_run_id, items = _load_backup(args.backup_file)
    total = len(items)
    if total == 0:
        print("No items to upload; exiting.")
        return

    print(f"Loaded {total} items from {args.backup_file} (run_id={base_run_id})")
    if args.dry_run:
        print("Dry-run enabled; API calls skipped.")
        return

    sent, failures = _ingest_batches(
        api_url=args.api_url,
        base_run_id=base_run_id,
        items=items,
        batch_size=args.batch_size,
        max_retries=args.max_retries,
    )

    print(f"Upload complete. Sent {sent}/{total} items.")
    if failures:
        print(f"{len(failures)} batches failed. Consider checking logs or rerunning.")


if __name__ == "__main__":
    main()
