"""SQLite structured store with WAL, R*Tree, and FTS5 support."""

from __future__ import annotations

import math
import re
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd


_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INDEXABLE_TYPES = {"identifier", "categorical", "temporal_event", "geospatial_boundary"}


class StructuredStore:
    def __init__(self, db_path: str):
        """
        Initialize SQLite with production settings:
        - PRAGMA journal_mode=WAL (concurrent reads)
        - PRAGMA mmap_size=2147483648 (2GB memory-mapped I/O for large datasets)
        - PRAGMA page_size=4096
        - PRAGMA cache_size=-64000 (64MB cache)
        """
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("SELECT 1")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA mmap_size=2147483648;")
        conn.execute("PRAGMA page_size=4096;")
        conn.execute("PRAGMA cache_size=-64000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def create_table(self, table_name: str, columns: dict, primary_key: str) -> None:
        """
        Create table dynamically from schema mapping.
        Auto-creates indexes on IDENTIFIER, CATEGORICAL, TEMPORAL_EVENT,
        and GEOSPATIAL_BOUNDARY columns.
        Creates FTS5 virtual table for any TEXT_SHORT columns.
        """
        table = self._safe_identifier(table_name)
        pk = self._safe_identifier(primary_key)

        column_defs: list[str] = []
        index_cols: list[str] = []
        text_short_cols: list[str] = []
        seen_cols: set[str] = set()

        for raw_col, raw_meta in columns.items():
            col = self._safe_identifier(str(raw_col))
            if col in seen_cols:
                continue
            seen_cols.add(col)

            logical_type = self._logical_type(raw_meta)
            sqlite_type = self._sqlite_type(logical_type)
            if col == pk:
                column_defs.append(f"\"{col}\" {sqlite_type} PRIMARY KEY")
            else:
                column_defs.append(f"\"{col}\" {sqlite_type}")

            if logical_type in _INDEXABLE_TYPES and col != pk:
                index_cols.append(col)
            if logical_type == "text_short":
                text_short_cols.append(col)

        if pk not in seen_cols:
            column_defs.append(f"\"{pk}\" TEXT PRIMARY KEY")

        create_sql = f"CREATE TABLE IF NOT EXISTS \"{table}\" ({', '.join(column_defs)});"
        with self._connect() as conn:
            conn.execute(create_sql)

            for col in index_cols:
                idx = self._safe_identifier(f"idx_{table}_{col}")
                conn.execute(f"CREATE INDEX IF NOT EXISTS \"{idx}\" ON \"{table}\"(\"{col}\");")

            if text_short_cols:
                fts_table = self._safe_identifier(f"{table}_fts")
                fts_columns = [pk] + [c for c in text_short_cols if c != pk]
                fts_defs = []
                for col in fts_columns:
                    if col == pk:
                        fts_defs.append(f"\"{col}\" UNINDEXED")
                    else:
                        fts_defs.append(f"\"{col}\"")
                conn.execute(
                    f"CREATE VIRTUAL TABLE IF NOT EXISTS \"{fts_table}\" "
                    f"USING fts5({', '.join(fts_defs)});"
                )
            conn.commit()

    def bulk_insert(self, table_name: str, data, primary_key: str = None, batch_size: int = 5000) -> int:
        """
        INSERT OR REPLACE using executemany with parameterized queries.
        Accepts pandas DataFrame or list of dicts.
        Returns rows inserted.
        """
        rows = self._to_records(data)
        if not rows:
            return 0

        table = self._safe_identifier(table_name)
        column_order = [self._safe_identifier(c) for c in rows[0].keys()]
        if primary_key and primary_key not in column_order:
            primary_key = None

        # Compatibility with ingest flow: create table on first insert if absent.
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;",
                (table,),
            ).fetchone()
        if not exists:
            inferred_columns = {col: {"type": self._infer_logical_type(rows, col, primary_key)} for col in column_order}
            inferred_pk = primary_key or column_order[0]
            self.create_table(table_name=table, columns=inferred_columns, primary_key=inferred_pk)

        placeholders = ", ".join(["?"] * len(column_order))
        quoted_cols = ", ".join(f"\"{c}\"" for c in column_order)
        insert_sql = f"INSERT OR REPLACE INTO \"{table}\" ({quoted_cols}) VALUES ({placeholders});"

        values = [tuple(record.get(col) for col in column_order) for record in rows]
        with self._connect() as conn:
            for start in range(0, len(values), batch_size):
                conn.executemany(insert_sql, values[start : start + batch_size])
            if primary_key:
                self._refresh_fts(conn, table, self._safe_identifier(primary_key))
            conn.commit()
        return len(values)

    def index_spatial(self, table_name: str, data, primary_key: str, lat_col: str, lng_col: str) -> None:
        """
        Create/populate R*Tree virtual table for geospatial queries.
        CREATE VIRTUAL TABLE IF NOT EXISTS {table}_spatial USING rtree(
            id, min_lat, max_lat, min_lng, max_lng
        );
        """
        if not primary_key:
            return

        rows = self._to_records(data)
        if not rows:
            return

        table = self._safe_identifier(table_name)
        pk = self._safe_identifier(primary_key)
        lat_key = self._safe_identifier(lat_col)
        lng_key = self._safe_identifier(lng_col)
        spatial_table = self._safe_identifier(f"{table}_spatial")
        id_map_table = self._safe_identifier(f"{table}_spatial_ids")

        with self._connect() as conn:
            conn.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS \"{spatial_table}\" USING rtree("
                "id, min_lat, max_lat, min_lng, max_lng);"
            )
            conn.execute(
                f"CREATE TABLE IF NOT EXISTS \"{id_map_table}\" ("
                "rid INTEGER PRIMARY KEY AUTOINCREMENT, "
                "pk TEXT UNIQUE NOT NULL);"
            )

            for row in rows:
                raw_pk = row.get(pk)
                raw_lat = row.get(lat_key)
                raw_lng = row.get(lng_key)
                if self._is_missing(raw_pk) or self._is_missing(raw_lat) or self._is_missing(raw_lng):
                    continue

                pk_value = str(raw_pk)
                lat_val = float(raw_lat)
                lng_val = float(raw_lng)

                conn.execute(f"INSERT OR IGNORE INTO \"{id_map_table}\" (pk) VALUES (?);", (pk_value,))
                rid_row = conn.execute(f"SELECT rid FROM \"{id_map_table}\" WHERE pk = ?;", (pk_value,)).fetchone()
                if rid_row is None:
                    continue
                rid = int(rid_row["rid"])
                conn.execute(
                    f"INSERT OR REPLACE INTO \"{spatial_table}\" (id, min_lat, max_lat, min_lng, max_lng) "
                    "VALUES (?, ?, ?, ?, ?);",
                    (rid, lat_val, lat_val, lng_val, lng_val),
                )
            conn.commit()

    def query(
        self,
        table_name: str,
        sql: str = None,
        filters: dict = None,
        columns: list = None,
        order_by: str = None,
        limit: int = None,
        aggregations: dict = None,
    ) -> list[dict]:
        """
        Flexible query. If sql is provided, run it directly (parameterized).
        Otherwise build from filters/columns/aggregations.
        Returns list of dicts (not DataFrame — keeps it JSON-serializable for the agent).
        """
        table = self._safe_identifier(table_name)

        with self._connect() as conn:
            if sql:
                rows = conn.execute(sql).fetchall()
                return [dict(r) for r in rows]

            params: list[Any] = []
            select_parts: list[str] = []

            if columns:
                for col in columns:
                    safe_col = self._safe_identifier(str(col))
                    select_parts.append(f"\"{safe_col}\"")

            if aggregations:
                for alias, expression in aggregations.items():
                    safe_alias = self._safe_identifier(str(alias))
                    expr = str(expression).strip()
                    if not re.fullmatch(r"[A-Za-z0-9_(),.*+\-/\s\"]+", expr):
                        raise ValueError(f"Unsafe aggregation expression: {expr}")
                    select_parts.append(f"{expr} AS \"{safe_alias}\"")

            select_clause = ", ".join(select_parts) if select_parts else "*"
            sql_parts = [f"SELECT {select_clause} FROM \"{table}\""]

            where_clause, where_params = self._build_where_clause(filters)
            if where_clause:
                sql_parts.append(f"WHERE {where_clause}")
                params.extend(where_params)

            if aggregations and columns:
                grouped_cols = ", ".join(f"\"{self._safe_identifier(str(c))}\"" for c in columns)
                sql_parts.append(f"GROUP BY {grouped_cols}")

            if order_by:
                sql_parts.append(f"ORDER BY {self._build_order_by(order_by)}")

            if limit is not None:
                sql_parts.append("LIMIT ?")
                params.append(int(limit))

            built_sql = " ".join(sql_parts)
            rows = conn.execute(built_sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_radius(self, table_name: str, center_lat: float, center_lng: float, radius_miles: float, limit: int = 100) -> list[str]:
        """
        Geospatial radius query using R*Tree bounding box + Haversine refinement.
        Returns list of primary key values within the radius.
        """
        detailed = self.query_radius_detailed(table_name, center_lat, center_lng, radius_miles, limit=limit)
        return [row["id"] for row in detailed]

    def query_radius_detailed(
        self,
        table_name: str,
        center_lat: float,
        center_lng: float,
        radius_miles: float,
        limit: int = 100,
    ) -> list[dict]:
        """Detailed radius query with distances for CLI display."""
        table = self._safe_identifier(table_name)
        spatial_table = self._safe_identifier(f"{table}_spatial")
        id_map_table = self._safe_identifier(f"{table}_spatial_ids")

        lat_delta = radius_miles / 69.0
        lng_delta = radius_miles / max(69.0 * math.cos(math.radians(center_lat)), 0.001)
        min_lat = center_lat - lat_delta
        max_lat = center_lat + lat_delta
        min_lng = center_lng - lng_delta
        max_lng = center_lng + lng_delta
        coarse_limit = max(limit * 20, 200)

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT m.pk AS id, s.min_lat AS lat, s.min_lng AS lng "
                f"FROM \"{spatial_table}\" s "
                f"JOIN \"{id_map_table}\" m ON m.rid = s.id "
                "WHERE s.min_lat BETWEEN ? AND ? "
                "AND s.min_lng BETWEEN ? AND ? "
                "LIMIT ?;",
                (min_lat, max_lat, min_lng, max_lng, coarse_limit),
            ).fetchall()

        matched: list[dict] = []
        for row in rows:
            distance = self._haversine_miles(center_lat, center_lng, float(row["lat"]), float(row["lng"]))
            if distance <= radius_miles:
                matched.append({"id": str(row["id"]), "distance_miles": round(distance, 4)})

        matched.sort(key=lambda item: item["distance_miles"])
        return matched[:limit]

    def get_stats(self, table_name: str) -> dict:
        """Row count, column info, index info, table size."""
        table = self._safe_identifier(table_name)
        with self._connect() as conn:
            row_count = int(conn.execute(f"SELECT COUNT(*) AS c FROM \"{table}\";").fetchone()["c"])
            columns = [dict(row) for row in conn.execute(f"PRAGMA table_info(\"{table}\");").fetchall()]
            indexes = [dict(row) for row in conn.execute(f"PRAGMA index_list(\"{table}\");").fetchall()]
            page_size = int(conn.execute("PRAGMA page_size;").fetchone()[0])
            page_count = int(conn.execute("PRAGMA page_count;").fetchone()[0])
            db_size_bytes = page_size * page_count
            table_size_bytes = None
            try:
                table_size_row = conn.execute("SELECT SUM(pgsize) AS size FROM dbstat WHERE name = ?;", (table,)).fetchone()
                if table_size_row and table_size_row["size"] is not None:
                    table_size_bytes = int(table_size_row["size"])
            except sqlite3.OperationalError:
                table_size_bytes = None

        return {
            "table": table,
            "row_count": row_count,
            "columns": columns,
            "indexes": indexes,
            "db_size_bytes": db_size_bytes,
            "table_size_bytes": table_size_bytes,
        }

    def list_datasets(self) -> list[str]:
        """List all tables (datasets) in the database."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' "
                "AND name NOT LIKE '%_spatial' "
                "AND name NOT LIKE '%_spatial_ids' "
                "AND name NOT LIKE '%_fts' "
                "AND name NOT LIKE '%_fts_%' "
                "ORDER BY name;"
            ).fetchall()
        return [str(row["name"]) for row in rows]

    def _build_where_clause(self, filters: dict | None) -> tuple[str, list[Any]]:
        if not filters:
            return "", []

        clauses: list[str] = []
        params: list[Any] = []

        for raw_col, raw_condition in filters.items():
            col = self._safe_identifier(str(raw_col))

            if not isinstance(raw_condition, dict):
                clauses.append(f"\"{col}\" = ?")
                params.append(raw_condition)
                continue

            op = str(raw_condition.get("op", "=")).upper()
            value = raw_condition.get("value")

            if op in {"IS NULL", "IS NOT NULL"}:
                clauses.append(f"\"{col}\" {op}")
            elif op == "IN":
                if not isinstance(value, (list, tuple)) or not value:
                    raise ValueError(f"IN requires a non-empty list for column '{col}'")
                placeholders = ", ".join(["?"] * len(value))
                clauses.append(f"\"{col}\" IN ({placeholders})")
                params.extend(value)
            elif op == "BETWEEN":
                if not isinstance(value, (list, tuple)) or len(value) != 2:
                    raise ValueError(f"BETWEEN requires two values for column '{col}'")
                clauses.append(f"\"{col}\" BETWEEN ? AND ?")
                params.extend([value[0], value[1]])
            elif op in {"=", "!=", ">", "<", ">=", "<=", "LIKE"}:
                clauses.append(f"\"{col}\" {op} ?")
                params.append(value)
            else:
                raise ValueError(f"Unsupported operator '{op}' for column '{col}'")

        return " AND ".join(clauses), params

    def _build_order_by(self, order_by: str) -> str:
        match = re.fullmatch(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*(ASC|DESC)?\s*", order_by, re.IGNORECASE)
        if not match:
            raise ValueError(f"Invalid order_by value: {order_by}")
        column = self._safe_identifier(match.group(1))
        direction = (match.group(2) or "ASC").upper()
        return f"\"{column}\" {direction}"

    def _refresh_fts(self, conn: sqlite3.Connection, table: str, primary_key: str) -> None:
        fts_table = self._safe_identifier(f"{table}_fts")
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?;",
            (fts_table,),
        ).fetchone()
        if not exists:
            return

        fts_columns = [row["name"] for row in conn.execute(f"PRAGMA table_info(\"{fts_table}\");").fetchall()]
        if not fts_columns:
            return

        if primary_key in fts_columns:
            ordered_cols = [primary_key] + [c for c in fts_columns if c != primary_key]
        else:
            ordered_cols = fts_columns

        quoted = ", ".join(f"\"{col}\"" for col in ordered_cols)
        conn.execute(f"DELETE FROM \"{fts_table}\";")
        conn.execute(f"INSERT INTO \"{fts_table}\" ({quoted}) SELECT {quoted} FROM \"{table}\";")

    def _logical_type(self, column_meta: Any) -> str:
        if isinstance(column_meta, dict):
            value = column_meta.get("type", "text_short")
        elif hasattr(column_meta, "value"):
            value = getattr(column_meta, "value")
        else:
            value = column_meta
        return str(value).strip().lower()

    def _sqlite_type(self, logical_type: str) -> str:
        if logical_type in {"numeric_continuous"}:
            return "REAL"
        if logical_type in {"numeric_discrete", "boolean"}:
            return "INTEGER"
        if logical_type in {"geospatial_coordinate"}:
            return "REAL"
        return "TEXT"

    def _to_records(self, data: Any) -> list[dict]:
        if isinstance(data, pd.DataFrame):
            cleaned = data.copy()
            cleaned = cleaned.where(pd.notna(cleaned), None)
            return [{str(k): self._py_value(v) for k, v in row.items()} for row in cleaned.to_dict(orient="records")]
        if isinstance(data, list) and (not data or isinstance(data[0], dict)):
            output: list[dict] = []
            for row in data:
                output.append({str(k): self._py_value(v) for k, v in row.items()})
            return output
        raise TypeError("data must be a pandas DataFrame or list[dict]")

    @staticmethod
    def _py_value(value: Any) -> Any:
        if hasattr(value, "item"):
            try:
                return value.item()
            except (TypeError, ValueError):
                return str(value)
        return value

    @staticmethod
    def _is_missing(value: Any) -> bool:
        return value is None or (isinstance(value, float) and math.isnan(value))

    def _infer_logical_type(self, rows: list[dict], column: str, primary_key: str | None) -> str:
        if primary_key and column == primary_key:
            return "identifier"

        col_l = column.lower()
        if "lat" in col_l or "lng" in col_l or "lon" in col_l:
            return "geospatial_coordinate"
        if "date" in col_l or "time" in col_l:
            return "temporal_event"
        if any(token in col_l for token in ("owner", "buyer", "seller", "agent", "broker", "llc", "company")):
            return "entity_reference"

        values = [row.get(column) for row in rows if not self._is_missing(row.get(column))]
        if not values:
            return "text_short"

        if all(isinstance(v, bool) for v in values):
            return "boolean"
        if all(isinstance(v, int) and not isinstance(v, bool) for v in values):
            return "numeric_discrete"
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
            return "numeric_continuous"

        lengths = [len(str(v)) for v in values]
        unique_ratio = len({str(v) for v in values}) / max(1, len(values))
        avg_length = sum(lengths) / max(1, len(lengths))
        if unique_ratio <= 0.2:
            return "categorical"
        if avg_length > 80:
            return "text_descriptive"
        return "text_short"

    @staticmethod
    def _safe_identifier(value: str) -> str:
        if not _IDENT_RE.fullmatch(value):
            raise ValueError(f"Unsafe SQL identifier: {value}")
        return value

    @staticmethod
    def _haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        earth_radius_miles = 3958.8
        dlat = math.radians(lat2 - lat1)
        dlng = math.radians(lng2 - lng1)
        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return earth_radius_miles * c
