# SRA — Stratified Retrieval Architecture for OpenClaw

An intelligent data layer that routes queries across four specialized stores — structured (SQLite), semantic (ChromaDB), geospatial (R*Tree), and knowledge graph (Graphiti/Neo4j) — based on what the question actually needs. Built for real estate transaction intelligence. Runs on OpenClaw.

Ask it "find renovated multi-family properties under $3M near the Bedford Ave L station" and it hits three stores in one query: geospatial for proximity, structured for price and type, semantic for "renovated" in descriptions. No single database can do that.

## Docs

| File | What's in it |
|---|---|
| [**ARCHITECTURE.md**](ARCHITECTURE.md) | How SRA works — the 4 stores, ingestion pipeline, query routing, skill system, agent configuration, and what's production-ready vs what needs upgrading |
| [**DEMO_README.md**](DEMO_README.md) | Full demo walkthrough with actual query results, distance scores, and annotations showing where the embedding model works well vs where it struggles |
| [**SYNTHETIC_DATA.md**](SYNTHETIC_DATA.md) | Description of the 2,500-row test dataset — column breakdown, embedded patterns (circular LLC trading, shared agents, 1031 exchanges), and how to regenerate |
| [**DEMO_TEST_SCRIPT.md**](sra-demo-test-script-v2.md) | The 20-test protocol used to validate the system — prompts, pass/fail criteria, scoring thresholds, and common failure patterns |

## Quick start

```bash
# Start graph infrastructure
docker-compose up -d

# Copy .env.example to .env and add your API keys
cp .env.example .env

# Ingest the demo dataset
cd ~/workspace
python3 -m sra.scripts.ingest \
  --file sra-data/bridge_test_data_2500.csv \
  --dataset bridge_nyc \
  --primary-key record_id

# Open OpenClaw webchat and start querying
```

## Repo structure

```
├── AGENTS.md                  # Agent routing protocol
├── SOUL.md                    # Agent identity (skill orchestrator)
├── HEARTBEAT.md               # Recurring skill compliance check
├── TOOLS.md                   # Tool definitions
├── MEMORY.md.example          # Session state template
├── skills/
│   ├── sra-ingest/            # Schema analysis + ingestion
│   ├── sra-structured/        # SQL, aggregation, geospatial queries
│   ├── sra-semantic/          # ChromaDB vector search
│   ├── sra-graph/             # Graphiti entity relationships
│   └── sra-status/            # Store health check
├── sra/
│   ├── scripts/               # Python skill implementations
│   └── lib/                   # Shared utilities
├── sra-data/                  # Data directory (gitignored except .gitkeep)
├── docker-compose.yml         # Neo4j + Graphiti containers
└── .env.example               # API key template
```
