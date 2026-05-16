from typing import Protocol

from hydradb.schemas import ChunkResult


class Reranker(Protocol):
    async def rerank(self, query: str, chunks: list[ChunkResult]) -> list[ChunkResult]: ...


class NoOpReranker:
    async def rerank(self, query: str, chunks: list[ChunkResult]) -> list[ChunkResult]:
        return chunks
