"""Compatibility shim for older imports.

Use ``sra.type_definitions`` as the canonical source.
"""

from sra.type_definitions import DataType, STORE_ROUTING

__all__ = ["DataType", "STORE_ROUTING"]
