import asyncio
import math
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class VectorRecord:
    id: str
    vector: list[float]
    tenant_id: str
    source_type: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class VectorHit:
    id: str
    score: float


class VectorStore(Protocol):
    async def initialize(self) -> None: ...

    async def upsert(self, records: list[VectorRecord]) -> None: ...

    async def search(
        self,
        vector: list[float],
        tenant_id: str,
        limit: int,
        source_types: list[str] | None = None,
    ) -> list[VectorHit]: ...

    async def ready(self) -> bool: ...

    async def close(self) -> None: ...


class MemoryVectorStore:
    def __init__(self) -> None:
        self._records: dict[str, VectorRecord] = {}
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        return None

    async def upsert(self, records: list[VectorRecord]) -> None:
        async with self._lock:
            self._records.update({record.id: record for record in records})

    async def search(
        self,
        vector: list[float],
        tenant_id: str,
        limit: int,
        source_types: list[str] | None = None,
    ) -> list[VectorHit]:
        allowed = set(source_types or [])
        hits = []
        for record in self._records.values():
            if record.tenant_id != tenant_id:
                continue
            if allowed and record.source_type not in allowed:
                continue
            score = sum(a * b for a, b in zip(vector, record.vector, strict=True))
            if math.isfinite(score):
                hits.append(VectorHit(id=record.id, score=score))
        return sorted(hits, key=lambda item: item.score, reverse=True)[:limit]

    async def ready(self) -> bool:
        return True

    async def close(self) -> None:
        self._records.clear()


class QdrantVectorStore:
    def __init__(self, url: str, collection: str, dimension: int) -> None:
        from qdrant_client import AsyncQdrantClient

        self._client = AsyncQdrantClient(url=url)
        self._collection = collection
        self._dimension = dimension

    async def initialize(self) -> None:
        from qdrant_client.models import Distance, VectorParams

        if not await self._client.collection_exists(self._collection):
            await self._client.create_collection(
                collection_name=self._collection,
                vectors_config=VectorParams(size=self._dimension, distance=Distance.COSINE),
            )

    async def upsert(self, records: list[VectorRecord]) -> None:
        from qdrant_client.models import PointStruct

        if not records:
            return
        await self._client.upsert(
            collection_name=self._collection,
            points=[
                PointStruct(
                    id=record.id,
                    vector=record.vector,
                    payload={
                        **record.payload,
                        "tenant_id": record.tenant_id,
                        "source_type": record.source_type,
                    },
                )
                for record in records
            ],
            wait=True,
        )

    async def search(
        self,
        vector: list[float],
        tenant_id: str,
        limit: int,
        source_types: list[str] | None = None,
    ) -> list[VectorHit]:
        from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

        must = [FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))]
        if source_types:
            must.append(FieldCondition(key="source_type", match=MatchAny(any=source_types)))
        response = await self._client.query_points(
            collection_name=self._collection,
            query=vector,
            query_filter=Filter(must=must),
            limit=limit,
        )
        return [VectorHit(id=str(point.id), score=point.score) for point in response.points]

    async def ready(self) -> bool:
        try:
            return await self._client.collection_exists(self._collection)
        except Exception:
            return False

    async def close(self) -> None:
        await self._client.close()
