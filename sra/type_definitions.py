from enum import Enum


class DataType(Enum):
    # → Structured Store (SQLite)
    NUMERIC_CONTINUOUS = "numeric_continuous"
    NUMERIC_DISCRETE = "numeric_discrete"
    CATEGORICAL = "categorical"
    BOOLEAN = "boolean"
    IDENTIFIER = "identifier"

    # → Knowledge Graph (Graphiti) AND Structured Store
    TEMPORAL_EVENT = "temporal_event"
    TEMPORAL_TIMESTAMP = "temporal_timestamp"
    ENTITY_REFERENCE = "entity_reference"
    RELATIONAL = "relational"

    # → Vector Store (ChromaDB)
    TEXT_DESCRIPTIVE = "text_descriptive"
    TEXT_SHORT = "text_short"
    TEXT_ADDRESS = "text_address"

    # → Geospatial (SQLite R*Tree) AND Structured Store
    GEOSPATIAL_COORDINATE = "geospatial_coordinate"
    GEOSPATIAL_BOUNDARY = "geospatial_boundary"


# Which store(s) each type routes to
STORE_ROUTING = {
    DataType.NUMERIC_CONTINUOUS: ["structured"],
    DataType.NUMERIC_DISCRETE: ["structured"],
    DataType.CATEGORICAL: ["structured"],
    DataType.BOOLEAN: ["structured"],
    DataType.IDENTIFIER: ["structured"],  # also used as linking key everywhere
    DataType.TEMPORAL_EVENT: ["structured", "graph"],
    DataType.TEMPORAL_TIMESTAMP: ["structured"],
    DataType.ENTITY_REFERENCE: ["structured", "graph"],
    DataType.RELATIONAL: ["structured", "graph"],
    DataType.TEXT_DESCRIPTIVE: ["vector"],  # primary key goes to structured too
    DataType.TEXT_SHORT: ["vector", "structured"],
    DataType.TEXT_ADDRESS: ["vector", "structured"],
    DataType.GEOSPATIAL_COORDINATE: ["structured", "geospatial"],
    DataType.GEOSPATIAL_BOUNDARY: ["structured"],
}
