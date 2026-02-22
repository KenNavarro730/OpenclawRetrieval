#!/usr/bin/env python3
"""CLI wrapper for semantic search over ingested dataset text collections."""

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
    return Path(__file__).resolve().parents[2]


WORKSPACE_ROOT = _resolve_workspace_root()
sys.path.insert(0, str(WORKSPACE_ROOT))

from sra.stores.vector_store import VectorStore  # noqa: E402


def _vector_dir() -> Path:
    return WORKSPACE_ROOT / "sra-data" / "vectors"


def _clip(text: str | None, max_len: int = 200) -> str:
    if not text:
        return ""
    compact = " ".join(str(text).split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3] + "..."


def _print_collection_table(rows: list[dict]) -> None:
    if not rows:
        print("No collections found.")
        return

    name_width = max(10, min(60, max(len(str(r.get("name", ""))) for r in rows)))
    count_width = 8

    print(f"{'COLLECTION'.ljust(name_width)} | {'COUNT'.rjust(count_width)}")
    print(f"{'-' * name_width}-+-{'-' * count_width}")
    for row in rows:
        print(f"{str(row.get('name', '')).ljust(name_width)} | {str(row.get('count', 'n/a')).rjust(count_width)}")


def _print_result_rows(rows: list[dict]) -> None:
    if not rows:
        print("No semantic matches found.")
        return

    for idx, row in enumerate(rows, start=1):
        metadata = row.get("metadata") or {}
        source_id = metadata.get("source_id", "(missing)")
        distance = row.get("distance")
        distance_str = "n/a" if distance is None else f"{float(distance):.4f}"
        snippet = _clip(row.get("document"), 200)

        print(f"[{idx}] id={row.get('id')} source_id={source_id} distance={distance_str}")
        print(f"    {snippet}")


def _parse_where(raw: str | None) -> dict | None:
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("--where must be a JSON object")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Semantic search for ingested dataset text")
    parser.add_argument("--dataset", help="Dataset name")
    parser.add_argument("--column", help="Text column name")
    parser.add_argument("--query", help="Semantic query text")
    parser.add_argument("--similar-to", help="Find docs similar to existing document ID")
    parser.add_argument("--max-results", type=int, default=10, help="Max results (1-50)")
    parser.add_argument("--where", help="Optional ChromaDB where filter as JSON object")
    parser.add_argument("--list-collections", action="store_true", help="List collections")
    args = parser.parse_args()

    max_results = max(1, min(int(args.max_results), 50))
    vector_dir = _vector_dir()
    vector_dir.mkdir(parents=True, exist_ok=True)

    try:
        store = VectorStore(str(vector_dir))
    except Exception as exc:  # pragma: no cover - env dependent
        print(f"ERROR: Failed to initialize vector store: {exc}")
        return 1

    if args.list_collections:
        rows = store.list_collections()
        _print_collection_table(rows)
        return 0

    if not args.dataset or not args.column:
        parser.error("--dataset and --column are required unless --list-collections is used")

    if bool(args.query) == bool(args.similar_to):
        parser.error("Provide exactly one of --query or --similar-to")

    collection_name = f"{args.dataset}_{args.column}"

    try:
        if args.query:
            where = _parse_where(args.where)
            rows = store.search(collection_name=collection_name, query=args.query, n_results=max_results, where=where)
            print(f"Collection: {collection_name}")
            print(f"Query: {args.query}")
            print(f"Results: {len(rows)}")
            print()
            _print_result_rows(rows)
            return 0

        rows = store.find_similar(collection_name=collection_name, doc_id=args.similar_to, n_results=max_results)
        print(f"Collection: {collection_name}")
        print(f"Similar to doc_id: {args.similar_to}")
        print(f"Results: {len(rows)}")
        print()
        _print_result_rows(rows)
        return 0

    except Exception as exc:  # pragma: no cover - runtime dependent
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
