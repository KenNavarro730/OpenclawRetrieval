#!/usr/bin/env python3
"""Status dashboard for Stratified Retrieval Architecture workspace."""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


def _resolve_workspace_root() -> Path:
    preferred = Path(os.path.expanduser("~/workspace"))
    if preferred.exists():
        return preferred
    return Path(__file__).resolve().parents[2]


WORKSPACE_ROOT = _resolve_workspace_root()
sys.path.insert(0, str(WORKSPACE_ROOT))

from sra.stores.graph_helpers import check_health  # noqa: E402


def _bytes_human(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{size} B"


def _capabilities(stores_used: dict[str, int]) -> list[str]:
    caps: list[str] = []
    if int(stores_used.get("structured", 0)) > 0:
        caps.append("Exact lookups, filters, aggregations")
    if int(stores_used.get("vector", 0)) > 0:
        caps.append("Semantic text similarity")
    if int(stores_used.get("graph", 0)) > 0:
        caps.append("Entity relationships / ownership chains")
    if int(stores_used.get("geospatial", 0)) > 0:
        caps.append("Radius / proximity search")
    return caps


def _store_distribution(stores_used: dict[str, int], total_columns: int) -> list[str]:
    lines: list[str] = []
    keys = ["structured", "vector", "graph", "geospatial"]
    for key in keys:
        count = int(stores_used.get(key, 0))
        pct = (count / total_columns * 100.0) if total_columns > 0 else 0.0
        lines.append(f"{key:10s}: {count:3d} cols ({pct:5.1f}%)")
    return lines


def _load_schema_mappings(schema_dir: Path) -> list[dict[str, Any]]:
    mappings: list[dict[str, Any]] = []
    for path in sorted(schema_dir.glob("*.yaml")):
        try:
            payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            payload = {"dataset": path.stem, "error": str(exc)}
        payload["_path"] = str(path)
        payload.setdefault("dataset", path.stem)
        mappings.append(payload)
    return mappings


def _sqlite_dataset_stats(structured_dir: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for db_file in sorted(structured_dir.glob("*.db")):
        table_count = 0
        row_count_total = 0
        try:
            conn = sqlite3.connect(str(db_file))
            conn.row_factory = sqlite3.Row
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
            ).fetchall()
            table_count = len(tables)
            for table in tables:
                name = table["name"]
                if name.endswith("_spatial") or name.endswith("_spatial_ids") or name.endswith("_fts"):
                    continue
                try:
                    c = conn.execute(f'SELECT COUNT(*) AS c FROM "{name}";').fetchone()["c"]
                    row_count_total += int(c)
                except Exception:
                    pass
            conn.close()
        except Exception:
            pass

        rows.append(
            {
                "dataset": db_file.stem,
                "db_file": str(db_file),
                "size_bytes": db_file.stat().st_size,
                "table_count": table_count,
                "row_count_total": row_count_total,
            }
        )
    return rows


def _chromadb_stats(vectors_dir: Path) -> tuple[list[dict[str, Any]], str | None]:
    try:
        from sra.stores.vector_store import VectorStore  # noqa: WPS433

        store = VectorStore(str(vectors_dir))
        collections = store.list_collections()
        return collections, None
    except Exception as exc:
        return [], str(exc)


def main() -> int:
    sra_data = WORKSPACE_ROOT / "sra-data"
    schema_dir = sra_data / "schema_mappings"
    structured_dir = sra_data / "structured"
    vectors_dir = sra_data / "vectors"

    schema_dir.mkdir(parents=True, exist_ok=True)
    structured_dir.mkdir(parents=True, exist_ok=True)
    vectors_dir.mkdir(parents=True, exist_ok=True)

    mappings = _load_schema_mappings(schema_dir)
    sqlite_stats = _sqlite_dataset_stats(structured_dir)
    graph_ok = check_health()
    chroma_collections, chroma_error = _chromadb_stats(vectors_dir)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print("=" * 88)
    print("SRA STATUS DASHBOARD")
    print(f"Workspace: {WORKSPACE_ROOT}")
    print(f"Generated: {now}")
    print("=" * 88)
    print()

    print("[DATASETS]")
    if not mappings:
        print("No schema mappings found in sra-data/schema_mappings/.")
    for mapping in mappings:
        dataset = mapping.get("dataset", "unknown")
        columns = mapping.get("columns") or {}
        total_columns = len(columns)
        total_rows = mapping.get("total_rows", "unknown")
        stores_used = mapping.get("stores_used") or {}
        print(f"- {dataset}")
        print(f"  rows: {total_rows} | columns: {total_columns} | mapping: {mapping.get('_path')}")

        for line in _store_distribution(stores_used, total_columns):
            print(f"  {line}")

        caps = _capabilities(stores_used)
        if caps:
            print("  capabilities:")
            for cap in caps:
                print(f"    - {cap}")
        else:
            print("  capabilities: (none detected)")
        print()

    print("[STORE HEALTH]")
    print(f"- Graphiti: {'UP' if graph_ok else 'DOWN'}")
    if not graph_ok:
        print("  suggestion: start Graphiti + FalkorDB Docker stack")

    print("- ChromaDB:")
    if chroma_error:
        print(f"  unavailable: {chroma_error}")
    else:
        total_docs = sum(max(0, int(item.get("count", 0))) for item in chroma_collections)
        print(f"  collections: {len(chroma_collections)} | documents: {total_docs}")
        for item in chroma_collections[:20]:
            print(f"    - {item.get('name')}: {item.get('count')} docs")
        if len(chroma_collections) > 20:
            print(f"    ... plus {len(chroma_collections) - 20} more collections")

    print("- SQLite:")
    if not sqlite_stats:
        print("  no SQLite dataset databases found")
    else:
        total_bytes = sum(item["size_bytes"] for item in sqlite_stats)
        print(f"  databases: {len(sqlite_stats)} | total size: {_bytes_human(total_bytes)}")
        for item in sqlite_stats:
            print(
                f"    - {item['dataset']}: {_bytes_human(item['size_bytes'])}, "
                f"tables={item['table_count']}, rows~{item['row_count_total']}"
            )

    print()
    print("Status report complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
