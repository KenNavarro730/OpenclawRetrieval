import tempfile
import unittest
from pathlib import Path

import pandas as pd

from sra.profiler.schema_profiler import SchemaProfiler


class TestSchemaProfiler(unittest.TestCase):
    def setUp(self) -> None:
        self.profiler = SchemaProfiler()

    def test_profile_file_csv(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "sample.csv"
            frame = pd.DataFrame(
                {
                    "sale_price": [100000, 250000, 400000],
                    "borough": ["Brooklyn", "Queens", "Brooklyn"],
                    "is_active": [True, False, True],
                }
            )
            frame.to_csv(csv_path, index=False)

            profile = self.profiler.profile_file(str(csv_path))

            self.assertIn("sale_price", profile)
            self.assertIn("borough", profile)
            self.assertIn("dtype", profile["sale_price"])
            self.assertIn("cardinality", profile["borough"])
            self.assertIn("null_rate", profile["is_active"])

    def test_get_total_rows_csv(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "sample.csv"
            frame = pd.DataFrame({"x": [1, 2, 3, 4]})
            frame.to_csv(csv_path, index=False)

            total_rows = self.profiler.get_total_rows(str(csv_path))
            self.assertEqual(total_rows, 4)


if __name__ == "__main__":
    unittest.main()
