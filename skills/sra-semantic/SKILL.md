---
name: sra-semantic
description: "Semantic similarity search on text data from ingested datasets. Use when 
the user asks about descriptions, characteristics, or wants to find similar items based 
on meaning rather than exact keywords. Handles questions like: 'find properties described 
as renovated', 'something similar to this listing', 'spacious pre-war apartments', 
'investment properties with value-add potential'. Also use for fuzzy text matching when 
exact SQL LIKE would miss semantic matches. Do NOT use for the agent's own memory — 
that's handled by OpenClaw's native memory_search."
---

# Semantic Search (ChromaDB)

## Search by description/meaning
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.semantic_search --dataset '$DATASET' --column '$TEXT_COLUMN' --query '$SEARCH_QUERY' --max-results 10"
````

## Find similar to a specific record
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.semantic_search --dataset '$DATASET' --column '$TEXT_COLUMN' --similar-to '$RECORD_ID' --max-results 10"
````

## List available text collections
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.semantic_search --list-collections"
````

## Notes
- Collections are named {dataset}_{column} (e.g., "properties_description")
- Results include a source_id that links back to the structured store
- To get full record details, take the source_ids and query sra-structured
- Lower distance = more relevant (0.0 = exact match)
