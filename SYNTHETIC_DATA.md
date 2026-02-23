# Synthetic Dataset: Bridge Advisory Group NYC

This repo ships with a synthetic data generator (`sra/scripts/generate_demo.py`) that creates realistic NYC real estate transaction data for testing the SRA pipeline. The demo dataset used throughout this repo is `bridge_test_data_2500.csv`.

## What's in it

2,500 rows. 36 columns. Simulates a mid-size M&A advisory firm's transaction ledger covering NYC residential and commercial real estate.

**Geography:** Manhattan (41%), Brooklyn (35%), Queens (14%), Bronx (10%). No Staten Island — intentional, mirrors how most NYC investment firms operate.

**Property types:** Condos, co-ops, multi-family, mixed-use, commercial, single family, townhouses, vacant land, parking. Weighted toward investment-grade properties.

**Date range:** January 2020 through December 2025.

**Price range:** $258K to $25M. Median $2.23M. Mean $3.32M. 202 rows have $0 sale price — these simulate deed transfers, estate conveyances, and LLC restructuring (not errors).

## Why synthetic

Real ACRIS data is public but messy. Real brokerage data is private. The synthetic dataset gives us clean, controllable data that exercises every SRA store without licensing concerns. The generator uses Faker plus hand-tuned distribution tables to produce:

- Realistic address formats and geocoordinates within actual NYC neighborhoods
- LLC and individual buyer/seller names with repeat-buyer patterns baked in
- Marketing-style descriptions with vocabulary that tests semantic search ("gut-renovated," "floor-to-ceiling windows," "exposed brick")
- Internal brokerage notes with operational language ("1031 exchange buyer," "seller motivated, estate situation")
- Listing agent names that overlap across buyers (tests entity relationship detection)

## Columns by SRA store routing

**Structured store (34 columns):** Everything numeric, categorical, or temporal. Sale price, bedrooms, bathrooms, sqft, year built, borough, neighborhood, property type, listing status, dates, agent names, buyer/seller names and types, brokerage.

**Semantic store (8 columns):** Text fields that benefit from embedding-based search. Description, internal notes, and a few other free-text fields.

**Geospatial store (2 columns):** Latitude and longitude. Indexed in an R*Tree for radius queries.

**Graph store (8 columns):** Entity reference columns — buyer name, seller name, brokerage, listing agent, buyer type, seller type. Fed to Graphiti for relationship extraction.

## Embedded patterns

The data has deliberate patterns for testing analytical queries:

- **Top 6 LLCs** (Metro Holdings, 245 Realty, Greenfield Capital, Chen Family Trust, Atlantic Ventures, Brooklyn Bridge Partners) account for ~33% of all transactions and operate across all 4 boroughs
- **Circular trading** between LLCs — Atlantic Ventures sells repeatedly to Metro Holdings, Greenfield buys from and sells to multiple top LLCs
- **Shared agents** — every top agent represents deals for 10+ of the top buyers
- **1031 exchange buyers** flagged in internal notes with tight closing timelines
- **Estate situations** in internal notes signaling motivated sellers
- **Neighborhood clustering** — the top LLCs concentrate in the same neighborhoods (Williamsburg, Chelsea, Brooklyn Heights, Greenpoint, Park Slope)

These patterns are intentional. They test whether the system can surface non-obvious connections across structured aggregation, semantic text search, and (eventually) graph entity resolution.

## Generating fresh data

```bash
cd ~/workspace
python3 -m sra.scripts.generate_demo --rows 2500 --output sra-data/bridge_test_data_2500.csv
```

Adjust `--rows` for larger or smaller datasets. The 40M-row ACRIS production target would use the same generator with `--rows 40000000` and a different seed.
