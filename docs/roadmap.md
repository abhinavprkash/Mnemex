# Roadmap

## Milestone 1 — foundation (this repository)

- Tenant-isolated Memories and versioned Knowledge APIs
- Background ingestion with status tracking
- Replaceable embedding and graph extraction interfaces
- Qdrant, Kuzu, and lexical hybrid retrieval adapters
- Local containers, migrations, tests, and CI

## Milestone 2 — retrieval quality

- Evaluate chunkers and production embedding models
- Add LLM-based entity resolution and temporal relationship extraction
- Tune fusion and graph expansion on LongMemEval-compatible fixtures
- Add reranking and retrieval traces

## Milestone 3 — reliability

- Durable worker queue, retries, dead-letter handling, and index reconciliation
- Authentication, API keys, quotas, and audit logs
- Object storage and PDF/HTML/Markdown parsers
- OpenTelemetry metrics and traces; latency and quality dashboards

## Decisions to confirm

1. Kuzu embedded in each worker versus a dedicated graph service.
2. Whether memory updates are append-only events or mutable snapshots.
3. Which hosted LLM/embedding provider is acceptable for the baseline benchmark.
4. The exact LongMemEval split and latency measurement environment.

