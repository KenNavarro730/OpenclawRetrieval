"""Two-pass classifier for SRA column routing.

Pass 1: deterministic heuristics with confidence scoring.
Pass 2: emit LLM fallback prompts for low-confidence columns.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from sra.classifier.heuristics import classify_column_heuristic
from sra.type_definitions import DataType, STORE_ROUTING


class ColumnClassifier:
    """Classifies dataset columns into SRA data types and target stores."""

    def __init__(self, llm_threshold: float = 0.7) -> None:
        self.llm_threshold = llm_threshold

    def classify_columns(self, profiles: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """Run pass-1 heuristics and pass-2 fallback prompt generation."""
        results: Dict[str, Dict[str, Any]] = {}
        for column_name, profile in profiles.items():
            predicted_type, confidence, rationale = classify_column_heuristic(column_name, profile)
            needs_llm = confidence < self.llm_threshold
            llm_prompt = self.build_llm_prompt(column_name, profile) if needs_llm else ""

            results[column_name] = {
                "type": predicted_type.value,
                "confidence": round(confidence, 3),
                "stores": STORE_ROUTING[predicted_type],
                "rationale": rationale,
                "needs_llm": needs_llm,
                "llm_prompt": llm_prompt,
            }
        return results

    def classify(self, column_name: str, profile: Dict[str, Any]) -> tuple[DataType, float]:
        """Compatibility helper used by CLI scripts."""
        predicted_type, confidence, _rationale = classify_column_heuristic(column_name, profile)
        return predicted_type, round(confidence, 3)

    def build_llm_prompt(self, column_name: str, profile: Dict[str, Any]) -> str:
        """Return a prompt string for the OpenClaw agent to run through its own LLM."""
        payload = {
            "column_name": column_name,
            "dtype": profile.get("dtype"),
            "cardinality": profile.get("cardinality"),
            "cardinality_ratio": profile.get("cardinality_ratio"),
            "null_rate": profile.get("null_rate"),
            "avg_length": profile.get("avg_length"),
            "sample_values": profile.get("sample_values", [])[:10],
        }
        enum_values = [data_type.value for data_type in DataType]
        return (
            "Classify this dataset column into exactly one DataType enum value.\n"
            "Use only this enum list:\n"
            f"{json.dumps(enum_values)}\n\n"
            "Column profile:\n"
            f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n"
            "Return strict JSON with keys: "
            "data_type, confidence(0-1), rationale, suggested_stores."
        )
