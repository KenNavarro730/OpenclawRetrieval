---
name: sra-graph
description: "Query the knowledge graph for entity relationships, ownership chains, 
transaction history, and temporal facts from ingested datasets. Use when the user asks: 
who owns what, who bought/sold to whom, transaction history for an address, which entities 
are connected, how ownership changed over time, which agents handle the most deals, 
LLC networks, or any question about relationships between people, properties, and 
organizations. Requires Graphiti + FalkorDB to be running (Docker)."
---

# Knowledge Graph (Graphiti)

## Search for relationships/facts
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.graph_query --dataset '$DATASET' --facts '$QUERY' --max-results 10"
````
Example: "Who owns properties in Brooklyn?"

## Search for entities (people, properties, orgs)
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.graph_query --dataset '$DATASET' --entities '$QUERY' --max-results 10"
````
Example: "John Smith" or "123 Bedford Ave"

## Get recent activity
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.graph_query --dataset '$DATASET' --recent 20"
````

## Check graph health
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.graph_query --health"
````

## Notes
- The --dataset flag scopes queries to that dataset's group_id in Graphiti
- If Graphiti is not running, this skill won't work — use sra-structured as fallback
- Entity relationships have temporal metadata (valid_at/invalid_at) for historical queries
- For cross-store queries, take entity names from here and query sra-structured for details
