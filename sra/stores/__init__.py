"""Persistence-layer helpers for structured, vector, and graph stores."""

StructuredStore = None
VectorStore = None

try:  # pragma: no cover - optional dependency environments
    from .structured_store import StructuredStore as _StructuredStore

    StructuredStore = _StructuredStore
except Exception:
    StructuredStore = None

try:  # pragma: no cover - optional dependency environments
    from .vector_store import VectorStore as _VectorStore

    VectorStore = _VectorStore
except Exception:
    VectorStore = None

__all__ = ["StructuredStore", "VectorStore"]
