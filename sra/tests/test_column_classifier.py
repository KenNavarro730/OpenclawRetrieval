import unittest

from sra.classifier.column_classifier import ColumnClassifier


class TestColumnClassifier(unittest.TestCase):
    def setUp(self) -> None:
        self.classifier = ColumnClassifier(llm_threshold=0.7)

    def test_numeric_continuous_price(self) -> None:
        results = self.classifier.classify_columns(
            {
                "sale_price": {
                    "dtype": "float64",
                    "cardinality": 100,
                    "cardinality_ratio": 0.98,
                    "null_rate": 0.0,
                    "sample_values": [100000.0, 250000.0, 315000.0],
                }
            }
        )
        self.assertEqual(results["sale_price"]["type"], "numeric_continuous")
        self.assertIn("structured", results["sale_price"]["stores"])
        self.assertFalse(results["sale_price"]["needs_llm"])

    def test_entity_reference_routes_to_graph(self) -> None:
        results = self.classifier.classify_columns(
            {
                "owner_name": {
                    "dtype": "object",
                    "cardinality": 60,
                    "cardinality_ratio": 0.6,
                    "null_rate": 0.0,
                    "avg_length": 16,
                    "sample_values": ["Acme LLC", "Orchard Capital", "Maple Holdings"],
                }
            }
        )
        self.assertEqual(results["owner_name"]["type"], "entity_reference")
        self.assertIn("graph", results["owner_name"]["stores"])

    def test_low_confidence_produces_llm_prompt(self) -> None:
        results = self.classifier.classify_columns(
            {
                "misc_field": {
                    "dtype": "object",
                    "cardinality": 95,
                    "cardinality_ratio": 0.95,
                    "null_rate": 0.15,
                    "avg_length": 8,
                    "sample_values": ["A1", "B2", "C3"],
                }
            }
        )
        self.assertTrue(results["misc_field"]["needs_llm"])
        self.assertIn("misc_field", results["misc_field"]["llm_prompt"])


if __name__ == "__main__":
    unittest.main()
