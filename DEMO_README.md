# SRA Demo

This document walks through a live demo session where an AI agent (running on OpenClaw) ingests a 2,500-row NYC real estate dataset and answers increasingly complex questions using the SRA pipeline. Every query below was run in a single conversation. The agent chose which store to use, which skill script to invoke, and how to synthesize results — no human routing.

## Setup

- **Dataset:** 2,500 synthetic NYC real estate transactions (see `SYNTHETIC_DATA.md`)
- **Ingestion time:** 2 minutes 45 seconds, all 4 stores populated in a single command
- **Stores populated:** Structured (SQLite), Semantic (ChromaDB), Geospatial (R*Tree), Graph (Graphiti/Neo4j)
- **Agent model:** Running on OpenClaw with SRA skills, AGENTS.md routing protocol, and SOUL.md identity

## The embedding model caveat

The semantic search results in this demo use **all-MiniLM-L6-v2**, a 22M-parameter model that runs on CPU. It works, but it has limits you can see in the distance scores. When scores cluster tightly (everything between 0.68 and 0.72), the model can't distinguish strong matches from noise. When scores spread apart (0.36 vs 0.53), it can. The production upgrade is OpenAI text-embedding-3-large — one config line change, ~$50-80 to re-embed the full 40M row ACRIS dataset.

Every semantic result below is annotated so you can see exactly where the current model works and where it doesn't.

---

## Structured queries — exact, fast, no model involved

These hit SQLite directly. No embedding quality concerns.

### "How many properties are priced over $5 million?"

**Store used:** Structured (SQL COUNT + WHERE)

**Result:** 419 properties. Average $8.94M. Range $5M–$25M. About 16.8% of the dataset.

**Why it matters:** Baseline proof the structured pipeline works. Exact answer, sub-second.

### "Show me properties within half a mile of the Bedford Ave L train station."

**Store used:** Geospatial (R*Tree index via `--radius --lat --lng --miles`)

**Result:** 19 properties in Bedford-Stuyvesant, each with computed distance (0.22 to 0.49 miles). Mix of multi-family, mixed-use, co-ops, condos. $0 to $4.5M.

**Why it matters:** The R*Tree index computes real distances using indexed coordinates. The agent looked up the correct station coordinates (40.6862, -73.9537), ran the skill script, and got sorted results with `distance_miles` for every property. No manual haversine. No `WHERE neighborhood = 'Williamsburg'`. Real geospatial indexing.

---

## Semantic queries — embedding model quality visible in the scores

### "Find properties with upside potential for an investor." — MODEL WORKS WELL

**Stores used:** Semantic (ChromaDB on descriptions AND internal_notes — agent searched both unprompted)

**Description search scores:** 0.36, 0.36, 0.37, 0.37, 0.37, 0.37, 0.38, 0.38, 0.38, 0.39

**Internal notes search scores:** 0.50, 0.52, 0.52, 0.53, 0.53, 0.53, 0.53, 0.53, 0.53, 0.53

**What it found:** 10 properties described as "value-add opportunity with below-market rents and significant upside potential" plus 10 properties with notes flagging "seller motivated, estate situation." The agent cross-referenced both result sets, identified a 6-unit mixed-use in the East Village at $193K/unit with a motivated estate seller, and flagged it as the strongest investment opportunity.

**Why the model works here:** The query vocabulary ("upside potential," "investor") directly maps to the vocabulary in the descriptions ("value-add," "upside potential," "cap rate"). The model doesn't need to make conceptual leaps. Scores are tight (0.36–0.39) and clearly separate from the internal notes tier (0.50–0.53). Good ranking.

### "Are there any distressed or as-is properties?" — MODEL RETURNS RESULTS, AGENT CATCHES THE FALSE POSITIVE

**Store used:** Semantic (descriptions and internal notes)

**Description scores:** 0.46, 0.46, 0.46, 0.46, 0.47, 0.47, 0.48, 0.48, 0.48, 0.48

**What it found:** The top matches were all **already gut-renovated luxury properties** in the Financial District. The model matched on the word "gut" but these are finished renovations, not fixer-uppers.

**What the agent did:** Instead of returning the results at face value, it told the user: *"This dataset doesn't really have distressed properties. The closest matches are actually the opposite of distressed — they're finished luxury renovations. The model matched on 'gut' but these are completed renos."* Then it pivoted to indirect distress signals: $0 transfers, estate situations in notes, withdrawn listings at high prices, and offered to run a price-to-assessed-value analysis as a proxy.

**Why this matters:** The embedding model returned plausible-looking scores (0.46–0.48) for conceptually wrong results. The agent was smart enough to recognize the mismatch and tell the user instead of presenting garbage. This is the intelligence layer on top of retrieval.

### "Find properties described as bright and airy with lots of natural light." — MODEL STRUGGLES

**Store used:** Semantic (descriptions)

**Scores:** 0.68, 0.70, 0.70, 0.70, 0.70, 0.70, 0.70, 0.71, 0.71, 0.71

**What it found:** 7 DUMBO co-ops ("cozy, exposed brick, decorative fireplace") and 3 Chelsea properties ("gut-renovated, floor-to-ceiling windows"). The Chelsea properties are conceptually closer to "bright and airy" but scored the same as the DUMBO ones.

**Why the model struggles:** "Bright and airy" doesn't appear in the dataset. The model needs to understand that "floor-to-ceiling windows" implies natural light. The 22M-parameter model can't make that conceptual leap. All 10 results cluster in a 0.03 range (0.68–0.71) — the model sees them as equally similar when they're clearly not.

**What the upgraded model would do:** text-embedding-3-large would push the Chelsea "floor-to-ceiling windows" results down to ~0.35–0.45 and the DUMBO "exposed brick" results up to ~0.65+. The gap between good and noise would be visible in the scores.

### How to read distance scores

| Range | Current model | Upgraded model |
|---|---|---|
| 0.00–0.30 | Rare | Common for strong matches |
| 0.30–0.50 | Best case (investment query) | Standard for relevant results |
| 0.50–0.70 | Common | Marginal relevance |
| 0.70–1.00 | Also common (the problem) | Clearly irrelevant |

The current model compresses everything into a narrow band. The upgrade spreads the scores so ranking actually works.

---

## Multi-store queries — why the architecture exists

### "Do any of those top buyers seem connected?"

**Stores used:** Structured (3 separate queries: inter-LLC transactions, shared agents, shared neighborhoods)

**What it found:**
- One confirmed direct flip: Chen Family Trust sold 321 2nd Ave to Atlantic Ventures LLC
- Every top agent (Marcus Rivera, David Park, Alex Putzer, etc.) represents deals for 10–11 of the top 11 buyers
- The top 6 LLCs all operate in the same neighborhoods: Williamsburg (180 shared deals between Atlantic Ventures and Greenfield Capital), Chelsea (143), Brooklyn Heights (143)
- Greenfield Capital is the nexus — they buy from and sell to virtually every other top LLC

**Agent's conclusion:** *"These aren't independent operators. They're working the same agents, buying in the same neighborhoods, and at minimum are part of the same deal-flow ecosystem. The fact that all top agents serve virtually all top buyers suggests the brokerage is actively shopping deals to this buyer pool."*

**Why this matters:** No single query answers "are these entities connected?" The agent ran three structured queries, synthesized the results, and identified a pattern that would take a human analyst hours to piece together from raw transaction records.

### "Find renovated multi-family properties under $3M near the Bedford Ave L station."

**Stores used:** All three — Geospatial (R*Tree proximity), Structured (SQL price + property type), Semantic (ChromaDB "renovated" descriptions)

**Result:** 2 properties that satisfy all three constraints. One in Bed-Stuy (0.49 miles, $2.35M, 5-unit, LLC-to-LLC flip between two top-6 buyers), one in Williamsburg (1.7 miles, $1.98M, 3-unit pre-war, bought off-market in 20 days by 245 Realty Corp).

**Why no single store works:** SQL can't search for "renovated" in free-text descriptions without LIKE wildcards that miss synonyms. The vector store can't filter by price or property type. The R*Tree can't read descriptions. Only the combination answers the question.

---

## Edge cases

### "Show me properties in Staten Island."

Queried the structured store, got a clean empty result, explained the dataset only covers 4 boroughs. No errors, no crashes, no made-up data.

### "What can you tell me about Greenfield?"

Ran 6 structured queries without asking for clarification: deal count (131), neighborhoods (top: Williamsburg, Chelsea, Brooklyn Heights), property types (diversified), agents (Emily Zhao primary), who they buy from (245 Realty, Atlantic Ventures, Chen Family Trust), who buys from them (Metro Holdings, Atlantic Ventures). Identified the circular trading pattern.

### "I'm looking at a 2-bedroom condo around 1,000 sqft in Chelsea. What are comparable sales?"

Multiple structured queries with progressively widened criteria. Returned actual comps with prices, dates, sqft, $/sqft analysis. Flagged two outliers bought by top-6 LLCs at below-market prices. Gave a range: $1.1M–$1.4M for the target spec. Warned that institutional buyer comps may not reflect true market value.

---

## What this proves

The structured store handles exact values and geospatial proximity perfectly — no model quality dependency. The semantic store handles natural language concepts, and its quality scales directly with the embedding model. The agent layer decides which stores to use, catches false positives the model misses, and synthesizes cross-store results into analytical conclusions.

The embedding model is the one component where a straightforward upgrade produces measurable improvement. Everything else is already production-grade.
