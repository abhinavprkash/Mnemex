import logging
import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hydradb.adapters.embedding import Embedder
from hydradb.adapters.extraction import GraphExtractor
from hydradb.adapters.graph import GraphStore
from hydradb.adapters.vector import VectorRecord, VectorStore
from hydradb.chunking import TextChunker
from hydradb.models import Chunk, IngestionJob, JobStatus, KnowledgeVersion, Memory, SourceType

logger = logging.getLogger(__name__)


class IngestionService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        chunker: TextChunker,
        embedder: Embedder,
        extractor: GraphExtractor,
        vectors: VectorStore,
        graph: GraphStore,
    ) -> None:
        self._sessions = session_factory
        self._chunker = chunker
        self._embedder = embedder
        self._extractor = extractor
        self._vectors = vectors
        self._graph = graph

    async def process(self, job_id: str) -> None:
        try:
            job, content = await self._load_and_mark_processing(job_id)
            texts = self._chunker.split(content)
            embeddings = await self._embedder.embed(texts)
            chunks: list[Chunk] = []
            graph_entities = {}
            graph_relations = {}

            for position, text in enumerate(texts):
                extraction = await self._extractor.extract(job.tenant_id, text)
                graph_entities.update({entity.id: entity for entity in extraction.entities})
                graph_relations.update(
                    {
                        (relation.source_id, relation.target_id, relation.relation): relation
                        for relation in extraction.relations
                    }
                )
                chunk_id = str(
                    uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"hydradb:{job.source_type.value}:{job.source_id}:{position}",
                    )
                )
                chunks.append(
                    Chunk(
                        id=chunk_id,
                        tenant_id=job.tenant_id,
                        source_type=job.source_type,
                        source_id=job.source_id,
                        parent_id=job.parent_id,
                        position=position,
                        content=text,
                        entities=[
                            {"id": entity.id, "name": entity.name, "kind": entity.kind}
                            for entity in extraction.entities
                        ],
                    )
                )

            await self._persist_chunks(job, chunks)
            await self._vectors.upsert(
                [
                    VectorRecord(
                        id=chunk.id,
                        vector=embedding,
                        tenant_id=chunk.tenant_id,
                        source_type=chunk.source_type.value,
                        payload={
                            "source_id": chunk.source_id,
                            "parent_id": chunk.parent_id,
                            "position": chunk.position,
                        },
                    )
                    for chunk, embedding in zip(chunks, embeddings, strict=True)
                ]
            )
            await self._graph.merge(
                job.tenant_id,
                list(graph_entities.values()),
                list(graph_relations.values()),
            )
            await self._mark_ready(job_id, len(chunks))
        except Exception as exc:
            logger.exception("Ingestion job %s failed", job_id)
            await self._mark_failed(job_id, str(exc))

    async def _load_and_mark_processing(self, job_id: str) -> tuple[IngestionJob, str]:
        async with self._sessions() as session:
            job = await session.get(IngestionJob, job_id)
            if job is None:
                raise ValueError(f"unknown ingestion job: {job_id}")
            job.status = JobStatus.processing
            job.error = None
            if job.source_type == SourceType.memory:
                source = await session.get(Memory, job.source_id)
            else:
                source = await session.get(KnowledgeVersion, job.source_id)
            if source is None:
                raise ValueError(f"source {job.source_id} no longer exists")
            content = source.content
            await session.commit()
            return job, content

    async def _persist_chunks(self, job: IngestionJob, chunks: list[Chunk]) -> None:
        async with self._sessions() as session:
            await session.execute(
                delete(Chunk).where(
                    Chunk.source_type == job.source_type,
                    Chunk.source_id == job.source_id,
                )
            )
            session.add_all(chunks)
            await session.commit()

    async def _mark_ready(self, job_id: str, chunk_count: int) -> None:
        async with self._sessions() as session:
            job = await session.get(IngestionJob, job_id)
            if job is not None:
                job.status = JobStatus.ready
                job.chunk_count = chunk_count
                await session.commit()

    async def _mark_failed(self, job_id: str, error: str) -> None:
        async with self._sessions() as session:
            job = await session.get(IngestionJob, job_id)
            if job is not None:
                job.status = JobStatus.failed
                job.error = error[:4000]
                await session.commit()
