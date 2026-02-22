---
name: sra-structured
description: "Query the structured data store for exact lookups, numeric filtering, 
aggregations, and geospatial proximity searches. Use when the user asks questions 
involving: specific values or ranges (price, sqft, counts), categories or types, 
mathematical operations (average, sum, count, min, max), comparisons between groups, 
location-based proximity (within X miles of, near, close to), or any question that 
can be answered with SQL. Also handles geospatial R*Tree queries for coordinate-based 
proximity."
---

# Structured Data Store (SQLite + R*Tree)

## SQL Query (most flexible)
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.structured_query --dataset '$DATASET' --sql '$SQL'"
````

## Filter Query (simpler syntax)
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.structured_query --dataset '$DATASET' --filters '$JSON_FILTERS' --limit 20"
````
Filters format: {"column": {"op": ">=", "value": 500000}}
Supported ops: =, !=, >, <, >=, <=, IN, BETWEEN, LIKE, IS NULL, IS NOT NULL

## Aggregation
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.structured_query --dataset '$DATASET' --sql 'SELECT borough, AVG(sale_price), COUNT(*) FROM $DATASET GROUP BY borough'"
````

## Geospatial Radius Query
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.structured_query --dataset '$DATASET' --radius --lat $LAT --lng $LNG --miles $RADIUS"
````
Returns property IDs within the radius. You can then query for full details on those IDs.

## List Available Datasets
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.structured_query --list-datasets"
````

## Important Notes
- Schema mapping is at sra-data/schema_mappings/{dataset}.yaml — read it to know column names
- The primary key is specified in the schema mapping — use it to join with other stores
- For complex joins across stores, query this store first for IDs, then query other stores
