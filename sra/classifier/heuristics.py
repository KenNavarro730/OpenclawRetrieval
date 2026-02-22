"""Heuristic classification logic for SRA column routing."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Optional, Tuple

from sra.type_definitions import DataType

NamePrediction = Tuple[DataType, float, str]


_NAME_PATTERNS: Tuple[Tuple[re.Pattern[str], DataType, float, str], ...] = (
    (re.compile(r"(?:^|_)(id|uuid|pk|primary_key)$", re.IGNORECASE), DataType.IDENTIFIER, 0.95, "identifier naming pattern"),
    (re.compile(r"(price|amount|cost|revenue|rent|value)", re.IGNORECASE), DataType.NUMERIC_CONTINUOUS, 0.88, "continuous numeric naming pattern"),
    (re.compile(r"(count|qty|quantity|units|beds|baths|rooms|year|age)\b", re.IGNORECASE), DataType.NUMERIC_DISCRETE, 0.83, "discrete numeric naming pattern"),
    (re.compile(r"(is_|has_|_flag$|active$|enabled$)", re.IGNORECASE), DataType.BOOLEAN, 0.92, "boolean naming pattern"),
    (re.compile(r"(owner|landlord|seller|buyer|agent|broker|company|llc|corp|contact)", re.IGNORECASE), DataType.ENTITY_REFERENCE, 0.86, "entity-reference naming pattern"),
    (re.compile(r"(relationship|parent|child|linked|related|association)", re.IGNORECASE), DataType.RELATIONAL, 0.82, "relational naming pattern"),
    (re.compile(r"(timestamp|datetime|created_at|updated_at|modified_at|ts$)", re.IGNORECASE), DataType.TEMPORAL_TIMESTAMP, 0.93, "timestamp naming pattern"),
    (re.compile(r"(event|closing_date|sale_date|appointment|milestone)", re.IGNORECASE), DataType.TEMPORAL_EVENT, 0.80, "temporal event naming pattern"),
    (re.compile(r"(^lat$|latitude|lon|lng|longitude|geo)", re.IGNORECASE), DataType.GEOSPATIAL_COORDINATE, 0.94, "geospatial coordinate naming pattern"),
    (re.compile(r"(address|street|city|state|zip|postal|neighborhood)", re.IGNORECASE), DataType.TEXT_ADDRESS, 0.86, "address naming pattern"),
    (re.compile(r"(description|remarks|summary|notes|comment|narrative)", re.IGNORECASE), DataType.TEXT_DESCRIPTIVE, 0.88, "descriptive text naming pattern"),
    (re.compile(r"(name|title|label|type|category|status)", re.IGNORECASE), DataType.TEXT_SHORT, 0.72, "short text naming pattern"),
)


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_strings(values: Iterable[Any]) -> list[str]:
    output: list[str] = []
    for value in values:
        if value is None:
            continue
        output.append(str(value).strip())
    return output


def _looks_like_identifier(sample_values: Iterable[Any]) -> bool:
    values = _as_strings(sample_values)
    if not values:
        return False
    score = 0
    for value in values:
        if re.fullmatch(r"[A-Za-z0-9_-]{6,64}", value):
            score += 1
    return (score / len(values)) >= 0.7


def _looks_like_address(sample_values: Iterable[Any]) -> bool:
    values = _as_strings(sample_values)
    if not values:
        return False
    score = 0
    for value in values:
        if re.search(r"\d+\s+\w+", value) or re.search(r"\b(st|street|ave|avenue|rd|road|blvd|lane|ln|dr|drive)\b", value, re.IGNORECASE):
            score += 1
    return (score / len(values)) >= 0.5


def infer_from_name(column_name: str) -> Optional[NamePrediction]:
    for pattern, data_type, confidence, reason in _NAME_PATTERNS:
        if pattern.search(column_name):
            return data_type, confidence, reason
    return None


def infer_from_profile(profile: Dict[str, Any]) -> Optional[NamePrediction]:
    dtype = str(profile.get("dtype", "")).lower()
    unique_ratio = _to_float(profile.get("cardinality_ratio"), 0.0)
    cardinality = int(_to_float(profile.get("cardinality"), 0.0))
    avg_length = _to_float(profile.get("avg_length"), 0.0)
    sample_values = profile.get("sample_values", [])

    if "bool" in dtype:
        return DataType.BOOLEAN, 0.96, "boolean dtype"

    if "datetime" in dtype:
        return DataType.TEMPORAL_TIMESTAMP, 0.94, "datetime dtype"

    if any(t in dtype for t in ("int", "float", "double", "decimal")):
        if unique_ratio <= 0.1 and cardinality <= 500:
            return DataType.NUMERIC_DISCRETE, 0.82, "numeric dtype with low cardinality"
        return DataType.NUMERIC_CONTINUOUS, 0.85, "numeric dtype with broad distribution"

    if any(t in dtype for t in ("object", "string", "str")):
        if _looks_like_address(sample_values):
            return DataType.TEXT_ADDRESS, 0.80, "string values resemble addresses"
        if _looks_like_identifier(sample_values) and unique_ratio > 0.95:
            return DataType.IDENTIFIER, 0.74, "high-cardinality token-like strings"
        if avg_length >= 80:
            return DataType.TEXT_DESCRIPTIVE, 0.86, "long-form text values"
        if unique_ratio <= 0.2:
            return DataType.CATEGORICAL, 0.78, "low-cardinality string values"
        if avg_length >= 20:
            return DataType.TEXT_SHORT, 0.72, "medium length free text"
        return DataType.TEXT_SHORT, 0.65, "short string values"

    if _to_float(profile.get("datetime_parse_rate"), 0.0) >= 0.8:
        return DataType.TEMPORAL_TIMESTAMP, 0.76, "values parse cleanly as datetimes"

    return None


def classify_column_heuristic(column_name: str, profile: Dict[str, Any]) -> NamePrediction:
    from_name = infer_from_name(column_name)
    from_profile = infer_from_profile(profile)

    if from_name and from_profile:
        n_type, n_conf, n_reason = from_name
        p_type, p_conf, p_reason = from_profile
        if n_type == p_type:
            merged_conf = min(0.99, max(n_conf, p_conf) + 0.08)
            return n_type, merged_conf, f"{n_reason}; corroborated by profile ({p_reason})"

        if n_conf >= p_conf:
            return n_type, n_conf * 0.85, f"{n_reason}; profile suggested {p_type.value} ({p_reason})"
        return p_type, p_conf * 0.85, f"{p_reason}; name suggested {n_type.value} ({n_reason})"

    if from_name:
        return from_name
    if from_profile:
        return from_profile

    return DataType.TEXT_SHORT, 0.40, "insufficient signal; defaulting to short text"
