#!/usr/bin/env python3
"""CLI wrapper for Graphiti relationship and temporal queries."""

from __future__ import annotations

import argparse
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

from sra.stores.graph_helpers import check_health, get_episodes, search_facts, search_nodes  # noqa: E402


def _is_error_payload(payload: Any) -> bool:
    return isinstance(payload, dict) and "error" in payload


def _print_graphiti_error(payload: Any) -> int:
    message = payload.get("error", "Unknown Graphiti error") if isinstance(payload, dict) else str(payload)
    print("ERROR: Graphiti query failed.")
    print(f"Detail: {message}")
    print("Suggestion: Start Graphiti + FalkorDB via Docker, then retry.")
    return 1


def _as_list(payload: Any, candidate_keys: list[str]) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in candidate_keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _format_valid_range(item: dict) -> str:
    valid_at = item.get("valid_at") or item.get("valid_from") or item.get("start_time")
    invalid_at = item.get("invalid_at") or item.get("valid_to") or item.get("end_time")
    if valid_at or invalid_at:
        return f"{valid_at or '?'} to {invalid_at or 'present'}"
    return "unknown"


def _fact_subject(item: dict) -> str:
    for key in ("entity_a", "source", "subject", "from", "head", "source_node"):
        value = item.get(key)
        if value:
            return str(value)
    return "Unknown A"


def _fact_object(item: dict) -> str:
    for key in ("entity_b", "target", "object", "to", "tail", "target_node"):
        value = item.get(key)
        if value:
            return str(value)
    return "Unknown B"


def _fact_relation(item: dict) -> str:
    for key in ("relationship", "relation", "predicate", "edge_type", "label"):
        value = item.get(key)
        if value:
            return str(value)
    return "related_to"


def _print_facts(rows: list[dict]) -> None:
    if not rows:
        print("No facts found.")
        return
    for item in rows:
        subj = _fact_subject(item)
        rel = _fact_relation(item)
        obj = _fact_object(item)
        valid_range = _format_valid_range(item)
        print(f"[{subj}] —({rel})→ [{obj}] (valid: {valid_range})")


def _entity_name(item: dict) -> str:
    for key in ("name", "label", "title", "id"):
        value = item.get(key)
        if value:
            return str(value)
    return "Unknown Entity"


def _entity_type(item: dict) -> str:
    for key in ("type", "entity_type", "node_type"):
        value = item.get(key)
        if value:
            return str(value)
    return "unknown"


def _entity_summary(item: dict) -> str:
    for key in ("summary", "description", "text", "details"):
        value = item.get(key)
        if value:
            summary = " ".join(str(value).split())
            if len(summary) > 180:
                return summary[:177] + "..."
            return summary
    return "(no summary)"


def _print_entities(rows: list[dict]) -> None:
    if not rows:
        print("No entities found.")
        return
    for item in rows:
        print(f"[{_entity_name(item)}] ({_entity_type(item)}) — {_entity_summary(item)}")


def _print_episodes(rows: list[dict]) -> None:
    if not rows:
        print("No recent episodes found.")
        return
    for idx, item in enumerate(rows, start=1):
        episode_body = item.get("episode_body") or item.get("text") or item.get("summary") or ""
        episode_body = " ".join(str(episode_body).split())
        if len(episode_body) > 180:
            episode_body = episode_body[:177] + "..."
        ts = item.get("created_at") or item.get("timestamp") or "unknown-time"
        print(f"{idx:>2d}. [{ts}] {episode_body}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Query Graphiti for SRA-ingested dataset relationships")
    parser.add_argument("--dataset", help="Dataset name (used as Graphiti group_id)")
    parser.add_argument("--facts", help="Fact/relationship query")
    parser.add_argument("--entities", help="Entity search query")
    parser.add_argument("--recent", type=int, help="Get recent episodes count")
    parser.add_argument("--max-results", type=int, default=10, help="Max results for fact/entity search")
    parser.add_argument("--health", action="store_true", help="Check Graphiti health (/healthcheck)")
    args = parser.parse_args()

    modes = [bool(args.facts), bool(args.entities), args.recent is not None, bool(args.health)]
    if sum(1 for m in modes if m) != 1:
        parser.error("Provide exactly one mode: --facts, --entities, --recent, or --health")

    if args.health:
        ok = check_health()
        if ok:
            print("Graphiti health: OK")
            return 0
        print("Graphiti health: DOWN")
        print("Checked endpoint: /healthcheck")
        print("Suggestion: Start Graphiti + FalkorDB via Docker, then retry.")
        return 1

    if not args.dataset:
        parser.error("--dataset is required for --facts, --entities, and --recent")

    if args.facts:
        payload = search_facts(query=args.facts, group_id=args.dataset, max_results=max(1, min(args.max_results, 100)))
        if _is_error_payload(payload):
            return _print_graphiti_error(payload)
        rows = _as_list(payload, ["facts", "results", "data", "items"])
        _print_facts(rows)
        return 0

    if args.entities:
        payload = search_nodes(query=args.entities, group_id=args.dataset, max_results=max(1, min(args.max_results, 100)))
        if _is_error_payload(payload):
            return _print_graphiti_error(payload)
        rows = _as_list(payload, ["nodes", "results", "data", "items"])
        _print_entities(rows)
        return 0

    payload = get_episodes(group_id=args.dataset, count=max(1, min(int(args.recent), 200)))
    if _is_error_payload(payload):
        return _print_graphiti_error(payload)
    rows = _as_list(payload, ["episodes", "results", "data", "items"])
    _print_episodes(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
