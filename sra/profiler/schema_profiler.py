"""File schema profiler used during SRA ingest analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd


class SchemaProfiler:
    def profile_file(self, file_path: str, sample_size: int = 10000) -> dict:
        """
        Profile each column: dtype, cardinality, null_rate, sample_values,
        and type-specific stats (min/max/mean for numeric, avg_length for string, etc.)

        Returns a dict of {column_name: profile_dict} that can be serialized to YAML.
        """
        sample_df = self._read_sample(file_path=file_path, sample_size=sample_size)
        total_rows = self.get_total_rows(file_path)

        profiles: Dict[str, Dict[str, Any]] = {}
        for column in sample_df.columns:
            series = sample_df[column]
            non_null = series.dropna()
            sample_values = [self._serialize_value(v) for v in non_null.head(10).tolist()]

            profile: Dict[str, Any] = {
                "dtype": str(series.dtype),
                "total_rows": int(total_rows),
                "sampled_rows": int(len(series)),
                "null_rate": float(series.isna().mean()) if len(series) else 0.0,
                "cardinality": int(non_null.nunique(dropna=True)),
                "cardinality_ratio": float(non_null.nunique(dropna=True) / max(len(non_null), 1)),
                "sample_values": sample_values,
            }

            if pd.api.types.is_numeric_dtype(series):
                numeric = pd.to_numeric(non_null, errors="coerce").dropna()
                profile.update(
                    {
                        "min": self._serialize_value(numeric.min()) if not numeric.empty else None,
                        "max": self._serialize_value(numeric.max()) if not numeric.empty else None,
                        "mean": float(numeric.mean()) if not numeric.empty else None,
                    }
                )
            elif pd.api.types.is_datetime64_any_dtype(series):
                dates = pd.to_datetime(non_null, errors="coerce").dropna()
                profile.update(
                    {
                        "min": self._serialize_value(dates.min()) if not dates.empty else None,
                        "max": self._serialize_value(dates.max()) if not dates.empty else None,
                    }
                )
            else:
                as_str = non_null.astype(str)
                lengths = as_str.str.len() if not as_str.empty else pd.Series(dtype="float64")
                parsed_dt = pd.to_datetime(as_str, errors="coerce") if not as_str.empty else pd.Series(dtype="datetime64[ns]")
                profile.update(
                    {
                        "avg_length": float(lengths.mean()) if not lengths.empty else 0.0,
                        "max_length": int(lengths.max()) if not lengths.empty else 0,
                        "datetime_parse_rate": float(parsed_dt.notna().mean()) if len(parsed_dt) else 0.0,
                    }
                )

            profiles[str(column)] = profile

        return profiles

    def get_total_rows(self, file_path: str) -> int:
        """Count total rows without loading entire file into memory."""
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in {".csv", ".tsv"}:
            with path.open("r", encoding="utf-8", errors="ignore") as handle:
                # subtract header row when present
                return max(sum(1 for _ in handle) - 1, 0)

        if ext in {".parquet", ".pq"}:
            import pyarrow.parquet as pq

            return int(pq.ParquetFile(path).metadata.num_rows)

        if ext in {".xlsx", ".xlsm"}:
            from openpyxl import load_workbook

            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                worksheet = workbook.active
                row_count = 0
                for _ in worksheet.iter_rows(values_only=True):
                    row_count += 1
                return max(row_count - 1, 0)
            finally:
                workbook.close()

        raise ValueError(f"Unsupported file type: {ext}")

    def _read_sample(self, file_path: str, sample_size: int) -> pd.DataFrame:
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in {".csv", ".tsv"}:
            separator = "\t" if ext == ".tsv" else ","
            return pd.read_csv(path, sep=separator, nrows=sample_size, low_memory=False)

        if ext in {".parquet", ".pq"}:
            import pyarrow.parquet as pq

            table = pq.ParquetFile(path).read()
            return table.to_pandas().head(sample_size)

        if ext in {".xlsx", ".xlsm"}:
            from openpyxl import load_workbook

            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                worksheet = workbook.active
                rows = worksheet.iter_rows(values_only=True)
                header = next(rows, None)
                if not header:
                    return pd.DataFrame()
                records = []
                for row in rows:
                    records.append(row)
                    if len(records) >= sample_size:
                        break
                return pd.DataFrame(records, columns=[str(x) if x is not None else "" for x in header])
            finally:
                workbook.close()

        raise ValueError(f"Unsupported file type: {ext}")

    @staticmethod
    def _serialize_value(value: Any) -> Any:
        if isinstance(value, pd.Timestamp):
            return value.isoformat()
        if hasattr(value, "item"):
            try:
                return value.item()
            except (TypeError, ValueError):
                return str(value)
        return value
