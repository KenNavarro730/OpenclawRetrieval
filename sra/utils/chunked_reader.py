"""Chunked file readers for large CSV/XLSX/Parquet datasets."""

from __future__ import annotations

from pathlib import Path
from typing import Generator

import pandas as pd


class ChunkedReader:
    def read_chunks(self, file_path: str, chunk_size: int = 10000) -> Generator[pd.DataFrame, None, None]:
        """
        Generator that yields pandas DataFrames of chunk_size rows.
        Handles CSV, XLSX, Parquet. Memory-efficient for files of any size.
        """
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in {".csv", ".tsv"}:
            separator = "\t" if ext == ".tsv" else ","
            yield from pd.read_csv(path, sep=separator, chunksize=chunk_size, low_memory=False)
            return

        if ext in {".parquet", ".pq"}:
            import pyarrow.parquet as pq

            parquet_file = pq.ParquetFile(path)
            for batch in parquet_file.iter_batches(batch_size=chunk_size):
                yield batch.to_pandas()
            return

        if ext in {".xlsx", ".xlsm"}:
            from openpyxl import load_workbook

            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                worksheet = workbook.active
                rows = worksheet.iter_rows(values_only=True)
                header = next(rows, None)
                if header is None:
                    return

                columns = [str(x) if x is not None else "" for x in header]
                batch = []
                for row in rows:
                    batch.append(row)
                    if len(batch) >= chunk_size:
                        yield pd.DataFrame(batch, columns=columns)
                        batch = []

                if batch:
                    yield pd.DataFrame(batch, columns=columns)
            finally:
                workbook.close()
            return

        raise ValueError(f"Unsupported file type: {ext}")
