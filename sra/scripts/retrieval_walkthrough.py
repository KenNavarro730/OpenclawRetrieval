#!/usr/bin/env python3
"""Detailed walkthrough showing how OpenClaw composes SRA skills for a real query."""

from __future__ import annotations

import argparse
import textwrap


def main() -> int:
    parser = argparse.ArgumentParser(description="Print an end-to-end OpenClaw retrieval walkthrough")
    parser.add_argument(
        "--query",
        default=(
            "Can you remind me what happened to those 2024-2025 houses in Chelsea "
            "we were looking at?"
        ),
        help="User query to demonstrate",
    )
    parser.add_argument("--dataset", default="nyc_real_estate", help="Dataset/group_id for examples")
    args = parser.parse_args()

    walkthrough = f"""
    OPENCLAW RETRIEVAL WALKTHROUGH

    STEP 1) USER SENDS
    "{args.query}"

    STEP 2) AGENT READS SKILL.MD DESCRIPTIONS
    The OpenClaw agent has SKILL.md descriptions in context and evaluates intent:

    - sra-structured: "exact lookups, numeric filtering, aggregations, geospatial proximity"
      Match: "2024-2025" is a date range filter and "Chelsea" is a neighborhood filter.

    - sra-semantic: "descriptions, similarity, fuzzy text matching"
      Weak match: "houses we were looking at" implies prior context, but this query is
      primarily about filtering and timeline facts.

    - sra-graph: "entity relationships, ownership chains, transaction history"
      Match: "what happened" implies transaction events over time.

    Agent decision: use sra-structured FIRST (date + location filter), then sra-graph
    (transaction history context).

    STEP 3) AGENT CALLS sra-structured
    Reads schema mapping for column names (`sale_date`, `neighborhood`, `property_type`), then runs:

    bash command:"cd ~/workspace && python -m sra.scripts.structured_query \
      --dataset '{args.dataset}' \
      --sql 'SELECT * FROM {args.dataset} WHERE neighborhood = "Chelsea" \
             AND sale_date BETWEEN "2024-01-01" AND "2025-12-31" \
             AND property_type IN ("Single Family", "Multi-Family", "Condo", "Co-op") \
             ORDER BY sale_date DESC LIMIT 20'"

    RESULT: Returns the matching properties with IDs, addresses, prices, sale dates, and types.

    STEP 4) AGENT CALLS sra-graph (transaction context)
    Uses dataset-scoped group_id and asks for event history:

    bash command:"cd ~/workspace && python -m sra.scripts.graph_query \
      --dataset '{args.dataset}' \
      --facts 'Chelsea residential property transactions 2024 2025' \
      --max-results 20"

    RESULT EXAMPLES:
    - [John Smith] —(purchased)→ [345 W 21st St] (valid: 2024-03-15 to present)
    - [Acme Properties LLC] —(sold)→ [345 W 21st St] (valid: 2024-03-15 to 2024-03-15)
    - [Chelsea Tower LLC] —(purchased)→ [200 W 23rd St] (valid: 2024-08-22 to present)

    STEP 5) AGENT ALSO CHECKS OPENCLAW NATIVE MEMORY
    Because the user said "we were looking at", agent invokes native memory_search over
    MEMORY.md + daily logs for prior discussion context.

    Example memory hit:
    "On January 15, I helped the user analyze Chelsea properties. They were focused on
    multi-family buildings on W 21st and W 23rd streets."

    This memory context narrows the structured/graph result set to the previously discussed assets.

    STEP 6) AGENT SYNTHESIZES ONE RESPONSE
    The agent combines:
    - structured results (what properties match)
    - graph results (what happened to them)
    - memory context (which ones the user cared about)

    Example response shape:
    "Based on our earlier Chelsea review, here is what happened in 2024-2025:

    345 W 21st Street — Sold by Acme Properties LLC to John Smith for $2.1M on March 15, 2024.
    This was the 3-unit multi-family you flagged as underpriced versus nearby comps.

    200 W 23rd Street — Purchased by Chelsea Tower LLC for $3.4M on August 22, 2024.
    It is still held by that LLC in the latest graph snapshot.

    Overall, Chelsea had 15 residential transactions in this window with average pricing near $1.8M."

    KEY INSIGHT THIS PROVES
    The OpenClaw agent is already the query router.

    We did NOT build a Python QueryRouter class. Instead, we wrote clear SKILL.md descriptions,
    and the agent naturally composes retrieval systems by intent:
    - "2024-2025 in Chelsea" -> date/location filtering -> sra-structured
    - "what happened" -> events/relationships -> sra-graph
    - "we were looking at" -> prior discussion context -> native memory_search

    Three retrieval systems, composed by the agent, producing one coherent answer.

    This is OpenClaw-native architecture: skills do storage/retrieval, agent does routing/synthesis.
    AGENTS.md and SOUL.md enforce that behavior for multi-store composition.
    """

    print(textwrap.dedent(walkthrough).strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
