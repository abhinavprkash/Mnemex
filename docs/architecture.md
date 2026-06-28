# Architecture

## Domain boundary

Memories are mutable observations tied to a user and optional session. Knowledge is a
named document with immutable versions. Both produce chunks, but keeping their source
records separate preserves lifecycle, authorization, and update semantics.

## Write path

1. Validate tenant ownership and create a source plus an ingestion job.
2. Normalize plain text and split it into overlapping chunks.
3. Generate deterministic embeddings (replaceable through the `Embedder` protocol).
4. Extract entities and simple relations (replaceable through the `GraphExtractor`
   protocol).
5. commit metadata, upsert vectors, and merge graph nodes/edges.
6. Mark the job ready or persist a useful failure.

The initial background runner is process-local. Production should move the same
`IngestionService` call to a durable queue such as Temporal, Dramatiq, or Celery.

## Read path

Semantic and lexical searches run independently. Reciprocal-rank fusion combines them
using configurable weights, which avoids pretending scores from different systems share
a scale. Entities attached to the top chunks seed a bounded Kuzu traversal. The response
contains ranked chunks and connecting graph paths.

## Storage ownership

PostgreSQL is authoritative for resources and jobs. Qdrant and Kuzu are rebuildable
indexes. Index writes are idempotent, and stable chunk UUIDs make replay safe.

## Current clean-room constraints

Only public behavior is replicated. Exact proprietary chunking, extraction prompts,
ranking coefficients, and benchmark data are unknown and must be measured independently.

