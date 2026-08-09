"""Shared helpers used by every tool: per-marketplace error isolation, raw
JSON persistence, and flattening raw records into CSV-safe rows.

Field names are intentionally left as each marketplace's API returns them
(no cross-marketplace schema unification) — the exact field names need
verification against live API responses anyway (see the `# verify` notes
in connectors/*/client.py), and guessing a unified schema on top of that
would just add a second layer of unverified assumptions.
"""

import csv
import json
import logging
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def save_raw_json(tool_name: str, marketplace: str, data: Any) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / f"{tool_name}_{marketplace}.json"
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except (TypeError, OSError):
        logger.exception("Failed to save raw data for %s/%s", tool_name, marketplace)
        raise
    return path


def flatten_record(marketplace: str, record: dict[str, Any]) -> dict[str, Any]:
    """Tag a raw record with its marketplace and JSON-encode any nested
    dict/list values so every row can share one flat CSV schema."""
    flat: dict[str, Any] = {"marketplace": marketplace}
    for key, value in record.items():
        flat[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
    return flat


def save_processed_csv(tool_name: str, rows: list[dict[str, Any]]) -> Path:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    path = PROCESSED_DIR / f"{tool_name}.csv"
    if not rows:
        logger.warning("No rows to save for %s — writing an empty CSV", tool_name)
        path.write_text("", encoding="utf-8")
        return path
    fieldnames = sorted({key for row in rows for key in row.keys()})
    try:
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    except OSError:
        logger.exception("Failed to save processed data for %s", tool_name)
        raise
    return path


def run_for_all_marketplaces(
    tool_name: str,
    fetchers: dict[str, Callable[[], list[dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Call each marketplace's fetch function (which should build its own
    client, so a missing-credentials error is caught here too). Saves raw
    JSON per marketplace even if another marketplace fails, and returns
    flattened rows ready for `save_processed_csv`.

    A broken or unconfigured marketplace is logged and skipped — it never
    blocks the others.
    """
    processed: list[dict[str, Any]] = []
    for marketplace, fetch in fetchers.items():
        try:
            records = fetch()
        except Exception:  # noqa: BLE001 - log and continue to the next marketplace
            logger.exception("Failed to fetch %s from %s", tool_name, marketplace)
            continue
        save_raw_json(tool_name, marketplace, records)
        processed.extend(flatten_record(marketplace, r) for r in records)
    return processed
