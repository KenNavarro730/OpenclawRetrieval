# Heartbeat Checklist

- [ ] Check if any ingestion checkpoints are pending (sra-data/checkpoints/*.json)
  - If found, resume ingestion using sra-ingest resume
- [ ] If Graphiti is running, check graph health via sra-graph status
