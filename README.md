# SRA — Stratified Retrieval Architecture for OpenClaw

An intelligent data layer that routes queries across four specialized stores — structured (SQLite), semantic (ChromaDB), geospatial (R*Tree), and knowledge graph (Graphiti/Neo4j) — based on what the question actually needs. Built for real estate transaction intelligence. Runs on OpenClaw.

Ask it "find renovated multi-family properties under $3M near the Bedford Ave L station" and it hits three stores in one query: geospatial for proximity, structured for price and type, semantic for "renovated" in descriptions. No single database can do that.

## Docs

| File | What's in it |
|---|---|
| [**ARCHITECTURE.md**](ARCHITECTURE.md) | How SRA works — the 4 stores, ingestion pipeline, query routing, skill system, agent configuration, and what's production-ready vs what needs upgrading |
| [**DEMO_README.md**](DEMO_README.md) | Full demo walkthrough with actual query results, distance scores, and annotations showing where the embedding model works well vs where it struggles |
| [**SYNTHETIC_DATA.md**](SYNTHETIC_DATA.md) | Description of the 2,500-row test dataset — column breakdown, embedded patterns (circular LLC trading, shared agents, 1031 exchanges), and how to regenerate |
| [**SRADEMOFINAL.pdf**](SRADEMOFINAL.pdf) | Complete demo transcript — 19/19 tests passed, every prompt and agent response with verdicts, store coverage stats, and scoring summary |

## Repo structure

```
├── AGENTS.md                       # Agent routing protocol
├── SOUL.md                         # Agent identity (skill orchestrator)
├── HEARTBEAT.md                    # Recurring skill compliance check
├── IDENTITY.md                     # Agent persona
├── BOOTSTRAP.md                    # Session initialization
├── TOOLS.md                        # Tool definitions
├── USER.md                         # User context
├── MEMORY.md.example               # Session state template
├── ARCHITECTURE.md                 # How SRA works
├── DEMO_README.md                  # Demo walkthrough with annotations
├── SYNTHETIC_DATA.md               # Test data description
├── SRADEMOFINAL.pdf                # Full demo transcript (19/19 passed)
├── skills/
│   ├── sra-ingest/SKILL.md         # Schema analysis + ingestion
│   ├── sra-structured/SKILL.md     # SQL, aggregation, geospatial queries
│   ├── sra-semantic/SKILL.md       # ChromaDB vector search
│   ├── sra-graph/SKILL.md          # Graphiti entity relationships
│   └── sra-status/SKILL.md         # Store health check
├── sra/
│   ├── classifier/                 # Column classifier + heuristics
│   ├── profiler/                   # Schema profiler
│   ├── stores/                     # Structured, vector, graph store implementations
│   ├── scripts/                    # Skill script entry points
│   ├── tests/                      # Unit tests
│   └── utils/                      # Chunked reader + helpers
├── sra-data/
│   └── bridge_test_data_2500.csv   # Demo dataset (2,500 NYC transactions)
├── docker-compose.yml              # Base containers
├── docker-compose.sra-graph.yml    # Neo4j + Graphiti containers
├── requirements-sra.txt            # Python dependencies
└── .env.example                    # API key template
```
