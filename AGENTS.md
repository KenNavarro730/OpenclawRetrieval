# Agent Operating Instructions

## Stratified Retrieval Architecture (SRA)

This workspace has a multi-layer data storage system. When users give you data files 
(CSV, Excel, Parquet), you MUST use the `sra-ingest` skill to classify and route it.
When users ask questions about ingested data, you choose the right skill(s) based on 
what they're asking:

- **Exact lookups, filtering, math, aggregations** → use `sra-structured`
  Examples: "How many properties cost under $1M?", "Average price in Brooklyn", 
  "Show me all commercial properties"
  
- **Descriptions, similarity, fuzzy text matching** → use `sra-semantic`
  Examples: "Find properties described as recently renovated", "Something similar to 
  this listing", "Spacious pre-war with character"

- **Relationships, ownership, entity questions, history** → use `sra-graph` 
  Examples: "Who owns the most properties?", "Transaction history for this address",
  "Which LLCs are connected?"

- **Location-based proximity** → use `sra-structured` (it has geospatial R*Tree built in)
  Examples: "Properties within half a mile of Times Square", "Near Central Park"

For complex questions, use MULTIPLE skills and combine the results yourself. You are 
the orchestrator — read the results from each skill and synthesize a coherent answer.

When combining results from multiple skills, always join on the primary key 
(stored in sra-data/schema_mappings/{dataset}.yaml after ingestion).

## Memory Rules

After ingesting a dataset, write a summary to MEMORY.md including:
- Dataset name, row count, column count
- Which stores received data and what percentage
- The primary key column
- Key statistics (date range, value ranges, top categories)

This way you remember what data you have even in new sessions.

## Data Ingestion Behavior

When a user pastes, uploads, or references a data file:
1. ALWAYS run sra-ingest analyze first to preview the classification
2. Show the user the proposed routing (which columns → which stores)
3. Ask for confirmation or overrides
4. Run full ingestion
5. Report the results including store distribution percentages
6. Write the summary to MEMORY.md
