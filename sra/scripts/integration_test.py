#!/usr/bin/env python3
"""End-to-end integration test for the SRA OpenClaw workspace."""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


def _resolve_workspace_root() -> Path:
    preferred = Path(os.path.expanduser("~/workspace"))
    if preferred.exists():
        return preferred.resolve()
    return Path(__file__).resolve().parents[2]


WORKSPACE_ROOT = _resolve_workspace_root()


@dataclass
class CheckResult:
    name: str
    passed: bool
    details: str


def _run_module(module: str, args: Sequence[str], timeout: int = 1800) -> tuple[int, str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{WORKSPACE_ROOT}{os.pathsep}{existing}" if existing else str(WORKSPACE_ROOT)

    cmd = [sys.executable, "-m", module, *args]
    completed = subprocess.run(
        cmd,
        cwd=str(WORKSPACE_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        check=False,
    )
    return completed.returncode, completed.stdout.strip(), completed.stderr.strip()


def _record(results: list[CheckResult], name: str, passed: bool, details: str) -> None:
    results.append(CheckResult(name=name, passed=passed, details=details))
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}: {details}")


def _ensure_workspace_alias(results: list[CheckResult]) -> bool:
    alias = Path.home() / "workspace"
    try:
        if alias.exists() or alias.is_symlink():
            if alias.resolve() != WORKSPACE_ROOT:
                _record(
                    results,
                    "workspace_alias",
                    False,
                    f"{alias} points to {alias.resolve()}, expected {WORKSPACE_ROOT}",
                )
                return False
            _record(results, "workspace_alias", True, f"{alias} already points to workspace root")
            return True

        alias.symlink_to(WORKSPACE_ROOT, target_is_directory=True)
        _record(results, "workspace_alias", True, f"created {alias} -> {WORKSPACE_ROOT}")
        return True
    except Exception as exc:  # pragma: no cover - filesystem permissions dependent
        _record(results, "workspace_alias", False, f"could not create/validate alias: {exc}")
        return False


def _load_schema_mapping(mapping_path: Path) -> dict:
    import yaml  # local import: optional dependency boundary

    payload = yaml.safe_load(mapping_path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"Invalid mapping payload in {mapping_path}")
    return payload


def _first_listing_id(db_path: Path, dataset: str) -> str:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(f'SELECT listing_id FROM "{dataset}" LIMIT 1;').fetchone()
        if row is None:
            raise ValueError("No rows found in dataset table")
        return str(row[0])
    finally:
        conn.close()


def _extract_tail(text: str, max_lines: int = 20) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines[-max_lines:]) if lines else "(no output)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run end-to-end SRA integration test")
    parser.add_argument("--dataset", default="nyc_real_estate", help="Dataset name for ingestion and queries")
    parser.add_argument("--rows", type=int, default=50000, help="Rows for generated demo data")
    parser.add_argument(
        "--demo-csv",
        help="Path to existing demo CSV (default: sra-data/demo/nyc_real_estate_50k.csv)",
    )
    parser.add_argument("--graph-sample-rate", type=float, default=0.1, help="Sampling rate for graph ingestion")
    parser.add_argument("--timeout", type=int, default=3600, help="Per-command timeout in seconds")
    parser.add_argument("--reuse-existing", action="store_true", help="Skip demo generation if CSV already exists")
    args = parser.parse_args()

    results: list[CheckResult] = []

    print("=" * 96)
    print("SRA INTEGRATION TEST")
    print(f"Workspace: {WORKSPACE_ROOT}")
    print(f"Dataset:   {args.dataset}")
    print("=" * 96)

    alias_ok = _ensure_workspace_alias(results)
    if not alias_ok:
        print("\nCannot continue without ~/workspace alias because skill scripts use that path.")
        return 1

    demo_csv = (
        Path(args.demo_csv).expanduser().resolve()
        if args.demo_csv
        else (WORKSPACE_ROOT / "sra-data" / "demo" / "nyc_real_estate_50k.csv")
    )
    demo_csv.parent.mkdir(parents=True, exist_ok=True)

    # 1) Generate demo data (or use existing)
    if args.reuse_existing and demo_csv.exists() and demo_csv.stat().st_size > 0:
        _record(results, "generate_demo", True, f"using existing demo dataset: {demo_csv}")
    else:
        if demo_csv.exists() and demo_csv.stat().st_size > 0:
            _record(results, "generate_demo_precheck", True, f"existing CSV found: {demo_csv}")
        rc, out, err = _run_module(
            "sra.scripts.generate_demo",
            ["--rows", str(args.rows), "--output", str(demo_csv)],
            timeout=args.timeout,
        )
        passed = rc == 0 and demo_csv.exists() and demo_csv.stat().st_size > 0
        detail = _extract_tail(out if passed else (out + "\n" + err))
        _record(results, "generate_demo", passed, detail)

    # 2) Full ingestion via same code path as sra-ingest
    rc, out, err = _run_module(
        "sra.scripts.ingest",
        [
            "--file",
            str(demo_csv),
            "--dataset",
            args.dataset,
            "--primary-key",
            "listing_id",
            "--graph-sample-rate",
            str(args.graph_sample_rate),
        ],
        timeout=args.timeout,
    )
    _record(
        results,
        "full_ingestion",
        rc == 0,
        _extract_tail(out if rc == 0 else (out + "\n" + err)),
    )

    data_dir = WORKSPACE_ROOT / "sra-data"
    mapping_path = data_dir / "schema_mappings" / f"{args.dataset}.yaml"
    db_path = data_dir / "structured" / f"{args.dataset}.db"

    # 3) Verify all stores populated
    mapping_ok = False
    mapping: dict = {}
    if mapping_path.exists():
        try:
            mapping = _load_schema_mapping(mapping_path)
            mapping_ok = True
            _record(results, "verify_schema_mapping", True, f"found mapping at {mapping_path}")
        except Exception as exc:
            _record(results, "verify_schema_mapping", False, f"invalid mapping: {exc}")
    else:
        _record(results, "verify_schema_mapping", False, f"missing mapping: {mapping_path}")

    structured_ok = False
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            row = conn.execute(f'SELECT COUNT(*) FROM "{args.dataset}";').fetchone()
            conn.close()
            count = int(row[0]) if row else 0
            structured_ok = count > 0
            _record(results, "verify_structured_store", structured_ok, f"{count} rows in {args.dataset}")
        except Exception as exc:
            _record(results, "verify_structured_store", False, f"query failed: {exc}")
    else:
        _record(results, "verify_structured_store", False, f"missing DB file: {db_path}")

    vector_ok = False
    try:
        from sra.stores.vector_store import VectorStore  # noqa: WPS433

        store = VectorStore(str(data_dir / "vectors"))
        collections = store.list_collections()
        dataset_collections = [c for c in collections if str(c.get("name", "")).startswith(f"{args.dataset}_")]
        doc_total = sum(max(0, int(c.get("count", 0))) for c in dataset_collections)
        vector_ok = bool(dataset_collections) and doc_total > 0
        _record(
            results,
            "verify_vector_store",
            vector_ok,
            f"collections={len(dataset_collections)}, docs={doc_total}",
        )
    except Exception as exc:
        _record(results, "verify_vector_store", False, f"vector store unavailable: {exc}")

    rc, out, err = _run_module("sra.scripts.graph_query", ["--health"], timeout=30)
    graph_health = rc == 0 and "OK" in out
    _record(results, "verify_graph_health", graph_health, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    graph_data_ok = False
    if graph_health:
        rc, out, err = _run_module(
            "sra.scripts.graph_query",
            ["--dataset", args.dataset, "--recent", "5"],
            timeout=60,
        )
        graph_data_ok = rc == 0
        _record(
            results,
            "verify_graph_store",
            graph_data_ok,
            _extract_tail(out if rc == 0 else (out + "\n" + err)),
        )
    else:
        _record(
            results,
            "verify_graph_store",
            False,
            "Graphiti unavailable; could not verify graph episodes",
        )

    # 4) Run 5 representative queries via skill scripts
    # Query 1: structured SQL filter/aggregation
    rc, out, err = _run_module(
        "sra.scripts.structured_query",
        [
            "--dataset",
            args.dataset,
            "--sql",
            f"SELECT neighborhood, COUNT(*) AS txns, ROUND(AVG(sale_price),0) AS avg_price "
            f"FROM {args.dataset} WHERE borough='Manhattan' GROUP BY neighborhood ORDER BY txns DESC LIMIT 5",
        ],
        timeout=120,
    )
    _record(results, "query_1_structured_sql", rc == 0, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    # Query 2: structured geospatial radius
    rc, out, err = _run_module(
        "sra.scripts.structured_query",
        [
            "--dataset",
            args.dataset,
            "--radius",
            "--lat",
            "40.7465",
            "--lng",
            "-74.0014",
            "--miles",
            "0.75",
            "--limit",
            "10",
        ],
        timeout=120,
    )
    _record(results, "query_2_structured_radius", rc == 0, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    # Query 3: semantic text query
    rc, out, err = _run_module(
        "sra.scripts.semantic_search",
        [
            "--dataset",
            args.dataset,
            "--column",
            "description",
            "--query",
            "spacious pre-war with exposed brick near park",
            "--max-results",
            "5",
        ],
        timeout=300,
    )
    _record(results, "query_3_semantic_search", rc == 0, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    # Query 4: semantic similar-to
    try:
        seed_id = _first_listing_id(db_path, args.dataset)
    except Exception as exc:
        seed_id = ""
        _record(results, "query_4_seed_id", False, f"could not read seed id: {exc}")

    if seed_id:
        rc, out, err = _run_module(
            "sra.scripts.semantic_search",
            [
                "--dataset",
                args.dataset,
                "--column",
                "description",
                "--similar-to",
                seed_id,
                "--max-results",
                "5",
            ],
            timeout=300,
        )
        _record(results, "query_4_semantic_similar", rc == 0, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    # Query 5: graph fact query
    rc, out, err = _run_module(
        "sra.scripts.graph_query",
        [
            "--dataset",
            args.dataset,
            "--facts",
            "Chelsea residential property transactions 2024 2025",
            "--max-results",
            "10",
        ],
        timeout=120,
    )
    _record(results, "query_5_graph_facts", rc == 0, _extract_tail(out if rc == 0 else (out + "\n" + err)))

    # 5) Summary
    print("\n" + "=" * 96)
    print("INTEGRATION TEST SUMMARY")
    print("=" * 96)

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    for result in results:
        status = "PASS" if result.passed else "FAIL"
        print(f"{status:4s} | {result.name}")

    print("-" * 96)
    print(f"Total checks: {total}")
    print(f"Passed:       {passed}")
    print(f"Failed:       {failed}")
    print(f"Score:        {passed}/{total} ({(passed / total * 100.0) if total else 0.0:.1f}%)")

    # Explicitly call out strict all-store verification block.
    all_stores_pass = all(
        r.passed
        for r in results
        if r.name
        in {
            "verify_schema_mapping",
            "verify_structured_store",
            "verify_vector_store",
            "verify_graph_health",
            "verify_graph_store",
        }
    )
    print(f"All stores populated/healthy: {'PASS' if all_stores_pass else 'FAIL'}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
