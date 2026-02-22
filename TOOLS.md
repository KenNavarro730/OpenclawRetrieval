# Local Tools

## SRA Infrastructure
- SQLite 3.x with WAL mode, R*Tree, and FTS5 modules (pre-installed)
- ChromaDB (pip install chromadb) — vector store with persistent storage
- Graphiti + FalkorDB via Docker — temporal knowledge graph
  - Graphiti REST API at http://localhost:8001
  - FalkorDB at localhost:6379
- Python 3.11+ with pandas, pyarrow, openpyxl, sentence-transformers

## SRA Data Paths
- Structured databases: ~/workspace/sra-data/structured/
- Vector collections: ~/workspace/sra-data/vectors/
- Schema mappings: ~/workspace/sra-data/schema_mappings/
- Ingestion reports: ~/workspace/sra-data/reports/
- Checkpoints: ~/workspace/sra-data/checkpoints/
