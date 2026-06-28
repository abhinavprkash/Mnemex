# HydraDB OSS

An open-source, graph-aware memory and retrieval layer for AI agents. The system keeps
short-lived, user-scoped **memories** separate from versioned **knowledge**, then returns
relevant chunks together with the entity paths that connect them.

This repository is an independent clean-room implementation based on public product
behavior. It is not affiliated with or endorsed by HydraDB.

## Architecture

- FastAPI provides the tenant-aware HTTP API.
- PostgreSQL stores tenants, source records, versions, chunks, and ingestion jobs.
- Qdrant handles semantic vector recall.
- Kuzu stores the entity graph locally in the API process.
- PostgreSQL full-text search provides lexical recall in production.
- A deterministic local embedder and extractor make development possible without API keys.

Ingestion follows `parse → chunk → embed → extract graph → index`. Retrieval combines
semantic and lexical scores, then expands the graph around entities found in the winning
chunks.

## Quick start

Requirements: Python 3.11+, Docker, and Docker Compose.

```bash
docker compose up --build
curl http://localhost:8000/health
```

Copy `.env.example` to `.env` only when you want to override the defaults.

For API development on the host:

```bash
python -m venv .venv
source .venv/bin/activate
make install
make infra-up
make migrate
make dev
```

Interactive API docs are at <http://localhost:8000/docs>.

## First request

```bash
TENANT_ID=$(curl -s -X POST http://localhost:8000/v1/tenants \
  -H 'content-type: application/json' \
  -d '{"name":"demo"}' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')

curl -X POST http://localhost:8000/v1/knowledge \
  -H 'content-type: application/json' \
  -d "{\"tenant_id\":\"$TENANT_ID\",\"name\":\"notes\",\"content\":\"Ada Lovelace worked with Charles Babbage on the Analytical Engine.\"}"
```

Set `INGESTION_INLINE=true` when you want ingestion to complete inside the request, which
is useful for scripts and integration tests. The default uses FastAPI background tasks;
a durable worker queue is intentionally left for the next milestone.

## API surface

- `POST /v1/tenants`
- `POST /v1/memories`
- `POST /v1/knowledge`
- `POST /v1/knowledge/{id}/versions`
- `GET /v1/jobs/{id}`
- `POST /v1/retrieve`
- `GET /health` and `GET /ready`

Every resource carries a `tenant_id`; retrieval queries are tenant-isolated.

## Development

```bash
make test
make lint
```

Design notes and the implementation roadmap live in [`docs/architecture.md`](docs/architecture.md)
and [`docs/roadmap.md`](docs/roadmap.md).
