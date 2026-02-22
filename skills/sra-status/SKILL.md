---
name: sra-status
description: "Check the status of the Stratified Retrieval Architecture. Shows which 
datasets are loaded, storage statistics, and system health. Use when the user asks 
'what data do I have', 'system status', 'storage stats', or 'what's loaded'."
---

# SRA System Status

## Full status report
````bash
bash command:"cd ~/workspace && python3 -m sra.scripts.status_report"
````

Shows:
- All ingested datasets with row counts and column counts
- Per-store statistics (SQLite size, ChromaDB collections, Graphiti health)
- Store distribution percentages per dataset
- Available query capabilities per dataset
