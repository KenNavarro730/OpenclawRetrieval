---
name: sra-ingest
description: "Classify and ingest data files (CSV, Excel, Parquet) into the Stratified 
Retrieval Architecture. Analyzes each column's data type and routes it to the optimal 
storage backend. Use whenever the user uploads, shares, references, or pastes data to 
be stored. Also use when the user says things like 'save this data', 'load this file', 
'remember this dataset', or 'ingest'."
---

# Data Ingestion — Stratified Retrieval Architecture

Classify data columns and route them to optimal storage backends.

## Step 1: Analyze schema (ALWAYS do this first)
```bash
bash command:"cd ~/workspace && python3 -m sra.scripts.analyze_schema --file '$FILE_PATH' --sample-size 10000"
```

This prints a table showing each column's detected type, confidence, and target store(s).
Show the user this table and ask if any columns should be reclassified before proceeding.

## Step 2: Run full ingestion
```bash
bash command:"cd ~/workspace && python3 -m sra.scripts.ingest --file '$FILE_PATH' --dataset '$DATASET_NAME' --primary-key '$PK_COLUMN'"
```

Optional flags:
- `--override column_name:data_type` — Override a column's classification
- `--graph-sample-rate 0.1` — Only send 10% of rows to graph (for datasets > 1M rows)
- `--skip-graph` — Skip graph ingestion entirely (fast mode, no entity extraction)
- `--skip-vectors` — Skip vector embedding (no semantic search)
- `--graph-only` — Skip schema profiling + all non-graph stores; stream CSV rows directly to Graphiti
- `--batch-size 50` — Graph send batch size with pacing between batches (recommended for queue stability)

## Graph-only re-ingestion (skips structured/vector/geospatial)
```bash
bash command:"cd ~/workspace && python3 -m sra.scripts.ingest --file '$FILE' --dataset '$DATASET' --primary-key '$KEY' --graph-only --batch-size 50"
```

## Step 3: Resume interrupted ingestion
```bash
bash command:"cd ~/workspace && python3 -m sra.scripts.ingest --resume --dataset '$DATASET_NAME'"
```

## After ingestion completes:

The script prints an ingestion report. You MUST:
1. Tell the user the total rows ingested
2. Tell the user the store distribution — what percentage of columns went to each store
3. Summarize what kinds of queries are now possible
4. Write a dataset summary to MEMORY.md so you remember it in future sessions
