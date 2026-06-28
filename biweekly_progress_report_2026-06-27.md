# Progress and Research Report

**Project:** Open-Source Implementation of HydraDB

**To:** Dr. Saty Raghavachary

**From:** Abhinav Prakash

**Period covered:** May 24–June 27, 2026

**Purpose:** Continuation of the May 10–24 progress report

## Executive Summary

During this reporting period, I moved the project from an architectural scaffold to a
functional research prototype. The repository now contains a tenant-aware API, ingestion
and retrieval pipelines, relational and vector storage adapters, knowledge version
creation, lexical–semantic rank fusion, graph-path enrichment, automated tests, a CI
workflow, and an initial evaluation smoke test.

The central result of this period is not yet a benchmark score. It is an architecture in
which the major retrieval components can be replaced and evaluated independently. This
is important because the current embedding and graph-extraction components are
deterministic development placeholders. They make the system reproducible and runnable
without external API keys, but they do not provide the semantic quality required for a
meaningful LongMemEval result.

The literature review also changed the project strategy. Recent memory systems such as
MemOS, EverMemOS, Hindsight, and ByteRover report strong results using substantially
different storage and retrieval designs [6–9]. Their results do not prove that graph
retrieval is unnecessary, because the systems differ in models, prompts, data processing,
and evaluation settings. They do, however, show that the value of each architectural
component should be established through controlled ablation rather than assumed in
advance. I have therefore adopted a benchmark-first development plan: establish a valid
non-graph baseline, add each major component separately, and measure its effect on
accuracy, latency, and operational complexity.

No official LongMemEval score is claimed in this report. The next meaningful milestone is
an evaluation run using a real embedding model, the official dataset format, answer
generation, and the benchmark's prescribed evaluation procedure.

## 1. Project Objective

The project aims to build an independent, open-source implementation of the publicly
described behavior of HydraDB: a memory and retrieval layer for AI agents that separates
user- and session-scoped **Memories** from versioned **Knowledge**.

The intended completed system will:

1. ingest conversational memories and document knowledge;
2. preserve tenant, user, session, source, version, and temporal metadata;
3. retrieve evidence using lexical, semantic, temporal, and—where beneficial—graph
   signals;
4. assemble retrieved evidence into a context suitable for answer generation;
5. support knowledge updates, temporal reasoning, and abstention;
6. provide reproducible benchmark and latency measurements; and
7. remain locally deployable as an open-source system.

## 2. Work Completed During This Period

| Area | Current implementation |
| --- | --- |
| API | Eight FastAPI routes covering tenants, memories, knowledge, knowledge versions, ingestion jobs, retrieval, health, and readiness |
| Relational storage | Async SQLAlchemy models and migrations for tenants, memories, knowledge, versions, chunks, and ingestion jobs |
| Vector storage | Qdrant adapter for deployment and an in-memory adapter for tests |
| Ingestion | Chunk → embed → extract → persist → vector index → graph merge, executable inline or through FastAPI background tasks |
| Retrieval | Dense and lexical candidate retrieval combined using weighted Reciprocal Rank Fusion with the standard `k = 60` constant [12] |
| Lexical search | PostgreSQL full-text search in deployment, with a deterministic token-overlap fallback for SQLite-based tests |
| Graph support | In-memory and Kuzu adapters; extracted entities from winning chunks are used to return related graph paths |
| Versioning | Creation and ingestion of successive Knowledge versions |
| Testing | Six tests are defined: four API/integration tests and two chunking unit tests |
| CI | A GitHub Actions workflow is configured to install the project, run Ruff lint and format checks, and execute Pytest |
| Evaluation | A five-example retrieval smoke test checks whether retrieved context contains a reference answer |

### 2.1 Ingestion Pipeline

The ingestion service accepts either a Memory or a Knowledge version, divides its content
into overlapping chunks, generates an embedding for each chunk, extracts candidate
entities and relations, stores the chunks in the relational database, writes vectors to
the configured vector store, and merges extracted relations into the configured graph
store.

Each ingestion request creates a job record with `pending`, `processing`, `ready`, or
`failed` state. Inline execution is useful for deterministic testing. The default
background-task mode demonstrates asynchronous request behavior, although it is not yet a
durable worker queue and would not survive process failure.

### 2.2 Retrieval Pipeline

The retrieval service currently runs two independent recall channels:

- **Semantic recall:** nearest-neighbor search over chunk embeddings.
- **Lexical recall:** PostgreSQL full-text ranking, or token overlap in the SQLite test
  environment.

The two ranked lists are combined using weighted Reciprocal Rank Fusion [12]. Entities
attached to the highest-ranked chunks then seed a bounded graph lookup. At present, the
graph output enriches the response with related paths; it does not yet introduce
additional chunks into the ranked result set. A later experiment will determine whether
graph-derived candidates improve retrieval quality enough to justify their cost.

### 2.3 Tenant Isolation and Knowledge Versions

Tenant identifiers are carried through relational records, vector payloads, retrieval
filters, and the in-memory graph keys. Tests verify that one tenant cannot retrieve
another tenant's stored content.

The API also supports successive versions of a Knowledge resource. The current
implementation stores and indexes each version. It does not yet implement explicit
`valid_from`/`valid_until` intervals, supersession rules, or “current version only”
retrieval. Those semantics are part of the temporal work described in Section 5.

### 2.4 Evaluation Scaffolding

The repository includes a five-question fixture representing information extraction,
multi-session recall, temporal reasoning, knowledge updates, and abstention. The current
script ingests the fixture, retrieves the top chunks, and checks whether the reference
answer appears as a substring in the retrieved context.

This is useful as a plumbing smoke test, but it is not equivalent to official
LongMemEval evaluation. A complete evaluation must support the official dataset schema,
retain timestamps and session structure, generate an answer from retrieved evidence, and
evaluate that answer using the prescribed benchmark procedure [1]. Retrieval recall and
end-to-end answer accuracy will be reported separately.

## 3. Engineering and Research Decisions

### 3.1 Treating Evaluation as an Architectural Tool

The original plan placed evaluation after ingestion and retrieval were complete. I have
reversed that order. Each future capability will be evaluated against a stable baseline:

- lexical only;
- dense only;
- lexical + dense fusion;
- fusion + reranking;
- fusion + temporal signals;
- fusion + graph-derived candidates; and
- the combined system.

This makes it possible to distinguish genuine quality improvements from additional
complexity.

### 3.2 Keeping Development Components Deterministic

The current `HashingEmbedder` and rule-based graph extractor are intentionally
deterministic. They allow API, storage, tenancy, and job behavior to be developed without
model downloads or paid services. Their limitation is equally important: a hash-based
representation has no general semantic understanding, while capitalized-phrase
co-occurrence is not a reliable knowledge-graph extraction method. Results produced with
these components must therefore be treated as software tests rather than evidence of
retrieval quality.

### 3.3 Reconsidering the Graph Backend

Kuzu was selected in the previous report because it provided an embedded property graph
with low operational overhead. Its upstream repository was archived on October 10, 2025
[22], following the acquisition of Kuzu by Apple [23]. The present repository still
contains the Kuzu adapter and Docker configuration, so migration is not yet complete.

The planned approach is:

1. remove Kuzu from the default deployment;
2. retain the abstract graph-store interface;
3. establish a non-graph retrieval baseline;
4. evaluate graph-derived candidate expansion; and
5. select a maintained graph backend only if the measured improvement warrants it.

LadybugDB, an actively maintained Kuzu fork, and Apache AGE, which adds graph capabilities
to PostgreSQL, are the leading replacement candidates. Their maintenance status,
tenant-isolation model, query support, packaging, and deployment cost will be compared
before a final choice is made.

### 3.4 Adding Interfaces Before Model Dependencies

A reranker protocol and no-op implementation have been added, but they are not yet
connected to the retrieval service. This keeps the intended extension point explicit
without claiming functionality that has not been integrated. Once a real embedding model
is in place, the reranker will be inserted between candidate fusion and final context
assembly.

## 4. Current Limitations

The prototype establishes the system's structure, but the following limitations prevent
it from being considered complete:

1. **No meaningful benchmark score yet.** The official LongMemEval dataset and evaluator
   have not been run end to end.
2. **Placeholder semantic components.** Embeddings and entity extraction do not yet use
   learned models.
3. **Incomplete temporal support.** A database migration introduces `event_time`
   columns, but the API, ORM models, ingestion logic, vector payloads, retrieval filters,
   and tests do not yet propagate or use them.
4. **No reranking in the active retrieval path.** The interface exists, but integration
   and model selection remain.
5. **Graph paths do not yet affect chunk ranking.** They are returned as response
   enrichment only.
6. **Version semantics are incomplete.** Multiple versions are stored, but supersession
   and valid-time behavior are not implemented.
7. **Background ingestion is not durable.** FastAPI background tasks must eventually be
   replaced by a persistent queue and worker model.
8. **Production security is incomplete.** Tenant isolation exists at the data-query
   level, but authentication, authorization, quotas, and audit logging are not yet
   implemented.
9. **Operational behavior needs broader testing.** Reindexing, deletion, partial failure,
   retries, concurrent version creation, backup, and recovery require explicit designs
   and tests.

## 5. Future Research and Development Directions

The following directions replace the earlier literature “tracks.” Together, they form the
work required to complete the project.

### Direction 1 — Establish a Valid Benchmark and Baseline

The first priority is to make evaluation scientifically valid and reproducible.
LongMemEval V1 evaluates memory over extended user–assistant histories across information
extraction, multi-session reasoning, temporal reasoning, knowledge updates, and
abstention [1]. LongMemEval V2 is related but materially different: it evaluates whether
agents acquire environment-specific experience from web trajectories [2]. It should
therefore be treated as a possible second target, not simply as a newer test split.

**Required work**

- implement an importer for the official LongMemEval V1 schema;
- preserve sessions, roles, timestamps, and answer-location metadata;
- separate retrieval recall from generated-answer accuracy;
- add answer generation from retrieved evidence;
- integrate the official or an explicitly documented equivalent evaluator;
- report accuracy by category, Recall@K, latency percentiles, indexing time, and cost;
- record model names, revisions, prompts, parameters, hardware, and random seeds; and
- run a full non-graph baseline before architectural ablations.

**Completion criterion:** a reproducible command produces a complete benchmark report
from a clean checkout.

### Direction 2 — Replace Placeholder Embeddings and Tune Hybrid Retrieval

The current embedder must be replaced before retrieval quality can be interpreted. Model
selection will be guided by MTEB evidence [15], local deployment constraints, context
length, licensing, memory consumption, and retrieval latency. E5 [16], BGE/BGE-M3 [17],
and GTE are initial candidates.

**Required work**

- create a configurable learned-embedding adapter;
- document model-specific query and passage prefixes;
- version embeddings so collections can be rebuilt safely;
- benchmark lexical-only, dense-only, and fused retrieval;
- tune RRF weights and candidate-pool sizes on a development set;
- tune Qdrant/HNSW recall–latency parameters [18]; and
- add batch embedding, caching, and reindexing support.

**Completion criterion:** a real embedding baseline with documented retrieval metrics and
repeatable index construction.

### Direction 3 — Improve Memory Extraction and Consolidation

Recent systems suggest that memory quality depends heavily on what is extracted and how
it is consolidated over time [5–9]. The project therefore needs to move beyond
capitalized-phrase co-occurrence.

**Required work**

- define typed extraction schemas for entities, relations, events, preferences, and
  claims;
- retain source spans and provenance for every extracted item;
- compare prompt-based extraction with a smaller dedicated model;
- distinguish episodic memory from stable semantic knowledge;
- merge duplicate entities and resolve aliases;
- update or invalidate extracted facts when new evidence conflicts with them; and
- evaluate extraction precision, recall, and downstream retrieval impact.

**Completion criterion:** extracted memories are typed, source-grounded, updateable, and
measurably improve an end-to-end benchmark category.

### Direction 4 — Complete Temporal and Version Semantics

Temporal reasoning and knowledge updates are central LongMemEval capabilities [1]. A
single creation timestamp is insufficient because the system must distinguish when an
event was true from when the database learned about it.

**Required work**

- propagate source `event_time` through API schemas, ORM models, chunks, and vector
  payloads;
- support time-range filters in lexical and vector retrieval;
- model valid time separately from ingestion/transaction time;
- add `valid_from`, `valid_until`, and supersession behavior where appropriate;
- define current-version versus historical-version retrieval;
- create temporal ordering and conflicting-update tests; and
- add temporal and recency signals to candidate scoring.

**Completion criterion:** the system can answer “what is true now?”, “what was true at
time T?”, and “what changed?” with traceable evidence.

### Direction 5 — Determine Whether the Graph Earns Its Operational Cost

Graph-based retrieval may help multi-hop association, entity-centered recall, provenance,
and temporal navigation [19, 20]. However, comparing published systems with different
models and prompts cannot isolate the graph's contribution. A controlled experiment is
required.

**Required work**

- remove the archived Kuzu backend from the default stack;
- compare LadybugDB, Apache AGE, and a no-dedicated-graph design;
- implement graph-derived candidate retrieval rather than response-only path display;
- define traversal depth, edge weighting, tenant isolation, and temporal edge semantics;
- compare no graph, graph enrichment, and graph candidate expansion;
- measure quality gain, write cost, query latency, memory use, and operational burden; and
- retain graph support only if the measured benefit is material.

**Completion criterion:** a documented ablation justifies either the selected graph
backend or the deliberate omission of a dedicated graph database.

### Direction 6 — Add Reranking, Context Assembly, and Answer Generation

Retrieval quality is not determined only by candidate recall. The system must order,
deduplicate, and present evidence so that a reader model can answer accurately. Bi-encoder
retrieval followed by a more expressive reranker is a standard two-stage design
[13, 14].

**Required work**

- connect the reranker protocol to the active retrieval path;
- evaluate a cross-encoder or late-interaction reranker;
- deduplicate overlapping chunks and group evidence by source/session;
- include temporal and provenance metadata in assembled context;
- control token budgets and ordering to reduce “lost in the middle” effects;
- add an answer-generation layer with citations to retrieved evidence; and
- implement calibrated abstention when evidence is absent or contradictory.

**Completion criterion:** the system produces grounded answers, not only ranked chunks,
and improves end-to-end accuracy without unacceptable latency.

### Direction 7 — Complete Production and Open-Source Readiness

A research prototype becomes a credible open-source implementation only when its failure
modes and deployment path are explicit.

**Required work**

- replace in-process background tasks with a durable queue and worker;
- make ingestion idempotent and retry-safe;
- support deletion, reindexing, and recovery after partial writes;
- add authentication, authorization, quotas, and audit logs;
- expand integration tests to PostgreSQL and Qdrant;
- add concurrency, migration, failure-injection, and tenant-isolation tests;
- expose structured logs, metrics, traces, and readiness diagnostics;
- provide a clean Docker Compose deployment and sample data;
- publish an API specification, architecture guide, benchmark methodology, and model
  configuration guide; and
- define a stable release process and compatibility policy.

**Completion criterion:** a new user can clone the repository, start the system, ingest
data, run a retrieval example, execute the tests, and reproduce the published benchmark.

## 6. Proposed Completion Roadmap

| Phase | Primary outcome | Exit evidence |
| --- | --- | --- |
| 1. Evaluation correctness | Official V1 importer, retrieval metrics, answer generation, evaluator | Reproducible baseline report |
| 2. Real semantic baseline | Learned embeddings and tuned lexical–dense fusion | Per-category Recall@K and latency |
| 3. Reading quality | Integrated reranker, context assembly, grounded answers, abstention | End-to-end accuracy report |
| 4. Temporal memory | Event-time propagation, supersession, historical retrieval | Temporal and update test suite |
| 5. Extraction and consolidation | Typed, grounded, updateable memories | Extraction and downstream ablations |
| 6. Graph decision | Measured graph candidate expansion and backend comparison | Graph/no-graph ablation report |
| 7. Production hardening | Durable jobs, recovery, security, observability, deployment | Release candidate and reproducibility guide |

The phases are intentionally ordered so that later complexity is introduced only after a
valid measurement system exists.

## 7. Questions for the Advisor

1. **Primary benchmark:** Should LongMemEval V1 remain the primary evaluation target,
   with V2 treated as a later extension because it measures a different agent-memory
   setting?
2. **Fidelity versus measured redesign:** Is a graph backend a required element of a
   faithful HydraDB reimplementation, or may the final architecture omit it if controlled
   experiments show little benefit?
3. **Model policy:** Should the reference configuration be fully local and open-weight,
   with hosted models offered only as optional adapters?
4. **Expected endpoint:** Should the final deliverable prioritize a research prototype
   with rigorous ablations, or a production-oriented open-source release with
   authentication, durable workers, and operational tooling?
5. **Evaluation target:** Is the previously discussed approximately 90% target tied to a
   specific LongMemEval variant, model, and judging protocol?

## 8. Plan for the Next Two Weeks

1. Convert the current five-example script into a clearly labeled retrieval smoke test.
2. Implement the official LongMemEval V1 data importer.
3. Add a configurable local embedding model and record its exact revision and settings.
4. Run lexical-only, dense-only, and fused retrieval baselines.
5. Integrate the reranker interface into the retrieval service.
6. Complete `event_time` propagation through the API, ORM, chunk, vector, and test layers.
7. Remove Kuzu from the default deployment and prepare a short LadybugDB-versus-Apache
   AGE decision note.
8. Publish a baseline report containing Recall@K, per-category results, indexing time, and
   latency percentiles.

## 9. Overall Assessment

The project has progressed from architectural planning to a functioning and extensible
prototype. The most important accomplishment is the separation of storage, embedding,
extraction, graph, and retrieval concerns, which makes controlled replacement and
evaluation possible.

The project is not yet at the stage where a benchmark score would be meaningful. The next
phase must prioritize evaluation validity and real semantic components. Once that baseline
exists, temporal reasoning, extraction, graph retrieval, and reranking can be added as
measured improvements rather than speculative complexity.

## References

1. Wu, D., Wang, H., Yu, W., Zhang, Y., Chang, K.-W., & Yu, D. “LongMemEval:
   Benchmarking Chat Assistants on Long-Term Interactive Memory.” *ICLR 2025*.
   arXiv:2410.10813.
2. Wu, D., Ji, Z., Kawatkar, A., et al. “LongMemEval-V2: Evaluating Long-Term Agent
   Memory Toward Experienced Colleagues.” arXiv:2605.12493, 2026.
3. Maharana, A., Lee, D.-H., Tulyakov, S., et al. “Evaluating Very Long-Term
   Conversational Memory of LLM Agents.” *ACL 2024*. arXiv:2402.17753.
4. Packer, C., Wooders, S., Lin, K., et al. “MemGPT: Towards LLMs as Operating
   Systems.” arXiv:2310.08560, 2023.
5. Xu, W., Mei, K., Gao, H., et al. “A-Mem: Agentic Memory for LLM Agents.”
   arXiv:2502.12110, 2025.
6. Li, Z., Song, S., Wang, H., et al. “MemOS: An Operating System for
   Memory-Augmented Generation in Large Language Models.” arXiv:2505.22101, 2025.
7. Hu, C., Gao, X., Zhou, Z., et al. “EverMemOS: A Self-Organizing Memory Operating
   System for Structured Long-Horizon Reasoning.” arXiv:2601.02163, 2026.
8. Latimer, C., Boschi, N., Neeser, A., et al. “Hindsight is 20/20: Building Agent
   Memory that Retains, Recalls, and Reflects.” arXiv:2512.12818, 2025.
9. Nguyen, A., Doan, D., Pham, H., et al. “ByteRover: Agent-Native Memory Through
   LLM-Curated Hierarchical Context.” arXiv:2604.01599, 2026.
10. Lewis, P., Perez, E., Piktus, A., et al. “Retrieval-Augmented Generation for
    Knowledge-Intensive NLP Tasks.” *NeurIPS 2020*. arXiv:2005.11401.
11. Robertson, S., & Zaragoza, H. “The Probabilistic Relevance Framework: BM25 and
    Beyond.” *Foundations and Trends in Information Retrieval*, 3(4), 333–389, 2009.
12. Cormack, G. V., Clarke, C. L. A., & Büttcher, S. “Reciprocal Rank Fusion
    Outperforms Condorcet and Individual Rank Learning Methods.” *SIGIR 2009*,
    758–759.
13. Reimers, N., & Gurevych, I. “Sentence-BERT: Sentence Embeddings using Siamese
    BERT-Networks.” *EMNLP 2019*. arXiv:1908.10084.
14. Khattab, O., & Zaharia, M. “ColBERT: Efficient and Effective Passage Search via
    Contextualized Late Interaction over BERT.” *SIGIR 2020*. arXiv:2004.12832.
15. Muennighoff, N., Tazi, N., Magne, L., & Reimers, N. “MTEB: Massive Text Embedding
    Benchmark.” arXiv:2210.07316, 2022.
16. Wang, L., Yang, N., Huang, X., et al. “Text Embeddings by Weakly-Supervised
    Contrastive Pre-training.” arXiv:2212.03533, 2022.
17. Xiao, S., Liu, Z., Zhang, P., & Muennighoff, N. “C-Pack: Packed Resources for
    General Chinese Embeddings.” arXiv:2309.07597, 2023; see also BGE-M3,
    arXiv:2402.03216.
18. Malkov, Y. A., & Yashunin, D. A. “Efficient and Robust Approximate Nearest
    Neighbor Search Using Hierarchical Navigable Small World Graphs.” *IEEE TPAMI*,
    2018. arXiv:1603.09320.
19. Gutiérrez, B. J., Shu, Y., Gu, Y., Yasunaga, M., & Su, Y. “HippoRAG:
    Neurobiologically Inspired Long-Term Memory for Large Language Models.”
    *NeurIPS 2024*. arXiv:2405.14831.
20. “Graph-based Agent Memory: Taxonomy, Techniques, and Applications.”
    arXiv:2602.05665, 2026.
21. “MemMachine: A Ground-Truth-Preserving Memory System for Personalized AI Agents.”
    arXiv:2604.04853, 2026.
22. KuzuDB. “Kuzu: Embedded Property Graph Database.” GitHub repository, archived
    October 10, 2025. <https://github.com/kuzudb/kuzu>.
23. University of Waterloo Cheriton School of Computer Science. “Waterloo-based graph
    database start-up Kùzu acquired by Apple.” February 24, 2026.

*Note: Several cited 2025–2026 works are recent preprints. Their reported results should
be interpreted using the exact dataset variant, model, prompt, and judging protocol
specified by each paper. Canonical citation metadata should be checked again before a
formal publication or thesis submission.*
