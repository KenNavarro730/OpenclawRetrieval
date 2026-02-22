#!/usr/bin/env python3
"""CLI wrapper for structured SQLite queries used by the sra-structured skill."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


def _resolve_workspace_root() -> Path:
    preferred = Path(os.path.expanduser("~/workspace"))
    if preferred.exists():
        return preferred
    # Fallback to the current repository layout.
    return Path(__file__).resolve().parents[2]


WORKSPACE_ROOT = _resolve_workspace_root()
sys.path.insert(0, str(WORKSPACE_ROOT))

from sra.stores.structured_store import StructuredStore  # noqa: E402


def _structured_dir() -> Path:
    return WORKSPACE_ROOT / "sra-data" / "structured"


def _truncate(value: Any, width: int) -> str:
    text = "" if value is None else str(value)
    if len(text) <= width:
        return text
    return text[: max(0, width - 3)] + "..."


def _print_table(rows: list[dict], max_rows: int = 50) -> None:
    if not rows:
        print("No results.")
        return

    display_rows = rows[:max_rows]
    has_more = len(rows) > max_rows

    headers: list[str] = []
    seen: set[str] = set()
    for row in display_rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                headers.append(key)

    widths: dict[str, int] = {}
    for header in headers:
        max_content = max(len(_truncate(row.get(header, ""), 60)) for row in display_rows)
        widths[header] = min(max(len(header), max_content), 60)

    header_line = " | ".join(header.ljust(widths[header]) for header in headers)
    separator = "-+-".join("-" * widths[header] for header in headers)
    print(header_line)
    print(separator)

    for row in display_rows:
        print(" | ".join(_truncate(row.get(header, ""), widths[header]).ljust(widths[header]) for header in headers))

    if has_more:
        print(f"\n... and {len(rows) - max_rows} more rows (output capped at {max_rows}).")


def _load_filters(raw: str | None) -> dict | None:
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("--filters must be a JSON object")
    return parsed


def _load_json_object(raw: str | None, flag: str) -> dict | None:
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"{flag} must be a JSON object")
    return parsed


def _parse_columns(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, list) or any(not isinstance(item, str) for item in parsed):
        raise ValueError("--columns must be a JSON array of strings")
    return parsed


def _list_datasets(structured_dir: Path) -> int:
    if not structured_dir.exists():
        print(f"Structured directory not found: {structured_dir}")
        return 1

    db_files = sorted(structured_dir.glob("*.db"))
    if not db_files:
        print("No datasets found.")
        return 0

    rows: list[dict] = []
    for db_file in db_files:
        store = StructuredStore(str(db_file))
        tables = store.list_datasets()
        rows.append(
            {
                "dataset": db_file.stem,
                "db_file": str(db_file),
                "size_mb": round(db_file.stat().st_size / (1024 * 1024), 3),
                "tables": ", ".join(tables) if tables else "(none)",
            }
        )

    _print_table(rows, max_rows=50)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Query SRA structured store")
    parser.add_argument("--dataset", help="Dataset name (maps to sra-data/structured/{dataset}.db)")
    parser.add_argument("--sql", help="Raw SQL to run")
    parser.add_argument("--filters", help="JSON filters object")
    parser.add_argument("--columns", help="JSON list of columns")
    parser.add_argument("--order-by", help="Order by clause, e.g. sale_price DESC")
    parser.add_argument("--limit", type=int, default=20, help="Result limit (max shown is always 50)")
    parser.add_argument("--aggregations", help="JSON dict of alias -> SQL aggregation expression")
    parser.add_argument("--radius", action="store_true", help="Run geospatial radius query")
    parser.add_argument("--lat", type=float, help="Center latitude")
    parser.add_argument("--lng", type=float, help="Center longitude")
    parser.add_argument("--miles", type=float, help="Radius in miles")
    parser.add_argument("--list-datasets", action="store_true", help="List available datasets")
    args = parser.parse_args()

    structured_dir = _structured_dir()
    structured_dir.mkdir(parents=True, exist_ok=True)

    if args.list_datasets:
        return _list_datasets(structured_dir)

    if not args.dataset:
        parser.error("--dataset is required unless --list-datasets is used")

    db_path = structured_dir / f"{args.dataset}.db"
    if not db_path.exists():
        print(f"Dataset DB not found: {db_path}")
        return 1

    store = StructuredStore(str(db_path))
    requested_limit = max(1, min(args.limit, 50))

    try:
        if args.radius:
            if args.lat is None or args.lng is None or args.miles is None:
                parser.error("--radius requires --lat, --lng, and --miles")

            rows = store.query_radius_detailed(
                table_name=args.dataset,
                center_lat=args.lat,
                center_lng=args.lng,
                radius_miles=args.miles,
                limit=requested_limit,
            )
            _print_table(rows, max_rows=50)
            return 0

        if args.sql:
            rows = store.query(table_name=args.dataset, sql=args.sql)
            _print_table(rows, max_rows=50)
            return 0

        filters = _load_filters(args.filters)
        columns = _parse_columns(args.columns)
        aggregations = _load_json_object(args.aggregations, "--aggregations")

        if not filters and not columns and not aggregations:
            parser.error("Provide one of: --sql, --radius, --filters, --columns, or --aggregations")

        rows = store.query(
            table_name=args.dataset,
            filters=filters,
            columns=columns,
            order_by=args.order_by,
            limit=requested_limit + 1,
            aggregations=aggregations,
        )

        truncated = rows[:requested_limit]
        _print_table(truncated, max_rows=50)
        if len(rows) > requested_limit:
            print(f"\n... and at least {len(rows) - requested_limit} more rows (increase filters to narrow results).")

        return 0

    except Exception as exc:  # pylint: disable=broad-except
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
