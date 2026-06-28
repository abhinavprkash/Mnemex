**Biweekly Progress Report**
**Project:** Open-Source Implementation of HydraDB
**To:** Dr. Saty Raghavachary
**From:** Abhinav Prakash
**Period:** May 10 – May 24, 2026
## Where I am
Most of these two weeks went into figuring out what we're actually building and reading around the problem. I haven't written real code yet, just some scaffolding. I wanted to share where my head is at before going further, since a couple of decisions probably need your input.
## What it actually does
The short version: it's a memory and retrieval layer for AI agents, built around a graph. You ingest documents and user interactions, and the system extracts entities and relationships at write time and stores them as a graph alongside the vectors. At query time you get back chunks plus the graph paths connecting them.
They split storage into two primitives:
- **Memories:** session state, per user
- **Knowledge:** documents, versioned
That's a cleaner separation than I've seen elsewhere.
They don't publish source, but the docs, OpenAPI spec, SDKs, and a benchmark paper are enough to work backward from. The architecture splits into:
- **Control plane:** auth, tenants, status
- **Async ingestion pipeline:** parse → chunk → embed → graph build
- **Sync retrieval pipeline:** hybrid recall over vectors, lexical index, and graph
Retrieval is hybrid: semantic plus lexical plus graph traversal, with a tunable blend.
Performance bar they claim: **~90% on LongMemEvals, sub-200ms latency.**
## Reading
I went through the HydraDB docs end-to-end, plus:
- **GraphRAG** by Microsoft: in progress
The closest open-source neighbor is **Zep/Graphiti:** temporal knowledge graphs for agents. **mem0** is in the same space but lighter. None of these is a drop-in, but Graphiti in particular is worth borrowing patterns from.
## Stack I'm leaning toward
| Layer | Choice | Why |
| --- | --- | --- |
| API | FastAPI | Standard, fast to scaffold |
| Vectors | Qdrant | Mature, easy to run locally |
| Graph | KuzuDB | Embedded, single process |
| Lexical / metadata | Postgres FTS + tables | Already need it for everything else |
| Entity extraction | LLM-based to start | Replace with smaller model later |
The argument for this stack is operational simplicity: anyone should be able to clone the repo and run it locally without much setup.
I also looked at building on Graphiti instead of from scratch. It would be faster, but their abstractions don't quite line up with the Memories/Knowledge split. I think a fresh build that borrows their patterns is the right call.
## What's in the repo
- FastAPI skeleton
- Tenant data model
- A couple of stub endpoints
Nothing functional yet.
## Next two weeks
- Read some documents and papers on LightRAG and the HydraDB
- Get ingestion working end-to-end into Qdrant, no graph yet
- First version of recall returning ranked chunks
- Short design doc on the graph extraction layer before I write it