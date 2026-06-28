import re
import time
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hydradb.adapters.embedding import Embedder
from hydradb.adapters.graph import GraphStore
from hydradb.adapters.vector import VectorStore
from hydradb.models import Chunk, SourceType
from hydradb.schemas import ChunkResult, GraphPath, RetrievalRequest, RetrievalResponse

TOKEN_PATTERN = re.compile(r"\b[\w'-]+\b", re.UNICODE)


class RetrievalService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        embedder: Embedder,
        vectors: VectorStore,
        graph: GraphStore,
        semantic_weight: float,
        lexical_weight: float,
    ) -> None:
        self._sessions = session_factory
        self._embedder = embedder
        self._vectors = vectors
        self._graph = graph
        self._semantic_weight = semantic_weight
        self._lexical_weight = lexical_weight

    async def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        started = time.perf_counter()
        source_types = request.source_types
        query_vector = (await self._embedder.embed([request.query]))[0]
        semantic = await self._vectors.search(
            query_vector,
            request.tenant_id,
            request.limit * 3,
            source_types,
        )
        lexical = await self._lexical_search(
            request.tenant_id,
            request.query,
            request.limit * 3,
            source_types,
        )

        semantic_weight = (
            request.semantic_weight
            if request.semantic_weight is not None
            else self._semantic_weight
        )
        lexical_weight = (
            request.lexical_weight if request.lexical_weight is not None else self._lexical_weight
        )
        fused = self._fuse(
            [hit.id for hit in semantic],
            [chunk_id for chunk_id, _ in lexical],
            semantic_weight,
            lexical_weight,
        )
        ranked_ids = [
            chunk_id
            for chunk_id, _ in sorted(fused.items(), key=lambda pair: pair[1], reverse=True)
        ][: request.limit]
        chunks = await self._load_chunks(ranked_ids)
        by_id = {chunk.id: chunk for chunk in chunks}
        max_score = max((fused[chunk_id] for chunk_id in ranked_ids), default=1.0)
        results = [
            ChunkResult(
                chunk_id=chunk_id,
                source_type=by_id[chunk_id].source_type,
                source_id=by_id[chunk_id].parent_id,
                content=by_id[chunk_id].content,
                score=round(fused[chunk_id] / max_score, 6),
                entities=by_id[chunk_id].entities,
            )
            for chunk_id in ranked_ids
            if chunk_id in by_id
        ]

        entity_ids = list(
            dict.fromkeys(
                entity["id"] for result in results for entity in result.entities if "id" in entity
            )
        )
        edges = await self._graph.paths(request.tenant_id, entity_ids, request.limit * 2)
        return RetrievalResponse(
            query=request.query,
            results=results,
            graph_paths=[GraphPath(**edge.__dict__) for edge in edges],
            took_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    async def _lexical_search(
        self,
        tenant_id: str,
        query: str,
        limit: int,
        source_types: list[str] | None,
    ) -> list[tuple[str, float]]:
        async with self._sessions() as session:
            dialect = session.bind.dialect.name if session.bind is not None else ""
            filters = [Chunk.tenant_id == tenant_id]
            if source_types:
                filters.append(Chunk.source_type.in_([SourceType(value) for value in source_types]))

            if dialect == "postgresql":
                document = func.to_tsvector("english", Chunk.content)
                terms = func.websearch_to_tsquery("english", query)
                rank = func.ts_rank_cd(document, terms)
                rows = await session.execute(
                    select(Chunk.id, rank.label("rank"))
                    .where(*filters, document.op("@@")(terms))
                    .order_by(rank.desc())
                    .limit(limit)
                )
                return [(chunk_id, float(score)) for chunk_id, score in rows]

            rows = await session.scalars(select(Chunk).where(*filters))
            query_tokens = set(TOKEN_PATTERN.findall(query.casefold()))
            scored = []
            for chunk in rows:
                document_tokens = set(TOKEN_PATTERN.findall(chunk.content.casefold()))
                if overlap := query_tokens & document_tokens:
                    scored.append((chunk.id, len(overlap) / max(len(query_tokens), 1)))
            return sorted(scored, key=lambda pair: pair[1], reverse=True)[:limit]

    async def _load_chunks(self, ids: list[str]) -> list[Chunk]:
        if not ids:
            return []
        async with self._sessions() as session:
            return list(await session.scalars(select(Chunk).where(Chunk.id.in_(ids))))

    @staticmethod
    def _fuse(
        semantic_ids: list[str],
        lexical_ids: list[str],
        semantic_weight: float,
        lexical_weight: float,
    ) -> dict[str, float]:
        scores: defaultdict[str, float] = defaultdict(float)
        for rank, chunk_id in enumerate(semantic_ids, start=1):
            scores[chunk_id] += semantic_weight / (60 + rank)
        for rank, chunk_id in enumerate(lexical_ids, start=1):
            scores[chunk_id] += lexical_weight / (60 + rank)
        return dict(scores)
