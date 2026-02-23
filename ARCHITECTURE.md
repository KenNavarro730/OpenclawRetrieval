# SRA — Stratified Retrieval Architecture

SRA is a data intelligence layer for OpenClaw that routes queries across four specialized stores based on what the question actually needs. Instead of dumping everything into one database, it puts each type of data where it works best and lets the AI agent decide how to combine them at query time.

## The problem it solves

A real estate transaction dataset has numbers (prices, sqft, dates), text (descriptions, internal notes), coordinates (lat/lng), and entities (buyers, sellers, agents, LLCs). If you put it all in one database:

- SQL can count and filter but can't understand that "floor-to-ceiling windows" means "bright and airy"
- Full-text search finds keywords but misses synonyms and meaning
- No standard database has a spatial index that computes actual distances
- Entity relationships (who sells to whom, which LLCs share agents) get lost in flat tables

SRA splits the data at ingestion time and recombines it at query time.

## The four stores

**Structured (SQLite + R*Tree)** — Handles exact values, counts, aggregations, filters, and geospatial proximity. Every numeric, categorical, and temporal column goes here. The R*Tree spatial index answers "properties within X miles of Y" using indexed coordinate lookups, not brute-force math.

**Semantic (ChromaDB)** — Handles meaning-based search on text columns. Descriptions, internal notes, and other free-text fields get embedded as vectors. "Find properties with upside potential" matches "value-add opportunity with below-market rents" even though the words are different.

**Graph (Graphiti + Neo4j)** — Handles entity relationships. Buyer names, seller names, agents, and LLCs are extracted as entities with typed relationships. Designed to answer "are these buyers connected?" and "who sells repeatedly to whom?" Currently uses Graphiti's MCP server for entity extraction.

**Geospatial (R*Tree)** — Lives inside the structured store but functions as its own query path. The R*Tree index on latitude/longitude enables radius queries that return sorted results with computed distances. Exposed through the same skill script with `--radius --lat --lng --miles` flags.

## How ingestion works

One command. One pass through the data.

```bash
python3 -m sra.scripts.ingest \
  --file sra-data/your_data.csv \
  --dataset your_dataset_name \
  --primary-key record_id
```

The ingestion pipeline:

1. **Column classifier** reads each column and assigns it to one or more stores using type inference and real estate heuristics. Numeric → structured. Free text → semantic. Lat/lng → geospatial. Entity references → graph. Some columns go to multiple stores.
2. **Schema profiler** generates a YAML mapping that records which columns went where, what types were assigned, and any overrides applied.
3. **Chunked loader** processes the data in batches to avoid memory issues on large datasets. Structured and geospatial load in bulk. Semantic embeds in chunks. Graph sends episodes in batches of 50 with rate limiting.
4. **Store distribution report** shows what went where and verifies all stores received data.

Overrides are available when the classifier gets it wrong:

```bash
--override recorded_date:temporal_event \
--override brokerage:entity_reference
```

## How querying works

The agent reads AGENTS.md at session start, which contains a 4-step routing protocol:

1. Identify query type (exact values? text similarity? relationships? proximity? data loading?)
2. Route to the right skill (exact → sra-structured, text → sra-semantic, relationships → sra-graph, proximity → sra-structured --radius, loading → sra-ingest)
3. If the query spans multiple types, call multiple skills and synthesize
4. If a skill returns poor results, fall back to the next best skill

The agent doesn't write SQL or Python to answer data questions. It invokes skill scripts that use the optimized indexes. This matters because ad-hoc code can't replicate R*Tree spatial lookups, FTS5 full-text search, or ChromaDB vector similarity — the skills exist because they're better than inline code.

## The five skills

Each skill is a directory under `skills/` with a `SKILL.md` that the agent reads to know when and how to use it.

**sra-ingest** — Schema analysis and data ingestion. Classifies columns, creates store mappings, runs the chunked ingestion pipeline, generates reports.

**sra-structured** — Queries the SQLite structured store. Supports raw SQL, JSON filter syntax, aggregations, and geospatial radius queries. Covers everything from "how many properties over $5M" to "properties within 0.5 miles of these coordinates."

**sra-semantic** — Queries ChromaDB vector collections. Supports query-by-text and find-similar-to-record. Returns results with distance scores. Covers "find properties described as renovated" and "show me listings similar to this one."

**sra-graph** — Queries the Graphiti knowledge graph via MCP. Covers entity relationships, ownership chains, and transaction histories. Falls back to structured queries when graph entity extraction produces unresolved results.

**sra-status** — Reports on what's loaded across all stores. Shows row counts, column counts, collection names, index status.

## Agent configuration files

**AGENTS.md** — The routing protocol and operational rules. Includes the 4-step query decision framework, the "never silently skip graph" rule, and the graph fallback protocol.

**SOUL.md** — Identity framing. Tells the agent it's a skill orchestrator, not a coder. "When a user asks a data question, your first action is to identify which SRA skill handles that query type and invoke it."

**HEARTBEAT.md** — Recurring self-check. Before executing any bash command to answer a data question, the agent asks itself: does an SRA skill handle this? Runs every message as a compliance checkpoint.

**MEMORY.md** — Session state. Auto-populated during ingestion with dataset metadata. Tells the agent what's loaded and where.

## What's production-ready and what isn't

**Production-ready:**
- Structured store (SQLite) — handles any size dataset, tested at 2,500 rows, designed for 40M+ (ACRIS scale)
- Geospatial index (R*Tree) — sub-second radius queries on indexed coordinates
- Semantic store (ChromaDB) — architecture works, embedding quality scales with model upgrade
- Ingestion pipeline — single-command, chunked, with overrides and reporting
- Skill routing — agent consistently uses skills instead of inline code after SOUL.md + HEARTBEAT.md enforcement

**Needs upgrade for production:**
- Embedding model — currently all-MiniLM-L6-v2 (22M params, CPU). Upgrade to text-embedding-3-large for better ranking. One config change + re-ingest. ~$50-80 for 40M rows.
- Graph entity extraction — Graphiti produces "Unknown A/B" entities instead of extracting real names from the data. Working but low quality. The structured fallback covers this gap.

## Requirements

- Python 3.12+
- SQLite (built into Python)
- ChromaDB (`pip install chromadb`)
- sentence-transformers (`pip install sentence-transformers`)
- Docker (for Neo4j and Graphiti containers)
- OpenClaw (for the agent runtime)

See `.env.example` for API keys and `docker-compose.yml` for container setup.
