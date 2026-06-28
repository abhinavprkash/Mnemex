import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from hydradb.adapters.extraction import ExtractedEntity, ExtractedRelation


@dataclass(frozen=True)
class GraphEdge:
    source: str
    relation: str
    target: str
    source_entity_id: str
    target_entity_id: str


class GraphStore(Protocol):
    async def initialize(self) -> None: ...

    async def merge(
        self,
        tenant_id: str,
        entities: list[ExtractedEntity],
        relations: list[ExtractedRelation],
    ) -> None: ...

    async def paths(self, tenant_id: str, entity_ids: list[str], limit: int) -> list[GraphEdge]: ...

    async def ready(self) -> bool: ...

    async def close(self) -> None: ...


class MemoryGraphStore:
    def __init__(self) -> None:
        self._entities: dict[tuple[str, str], ExtractedEntity] = {}
        self._edges: dict[tuple[str, str, str], ExtractedRelation] = {}
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        return None

    async def merge(
        self,
        tenant_id: str,
        entities: list[ExtractedEntity],
        relations: list[ExtractedRelation],
    ) -> None:
        async with self._lock:
            for entity in entities:
                self._entities[(tenant_id, entity.id)] = entity
            for relation in relations:
                self._edges[(tenant_id, relation.source_id, relation.target_id)] = relation

    async def paths(self, tenant_id: str, entity_ids: list[str], limit: int) -> list[GraphEdge]:
        seeds = set(entity_ids)
        output = []
        for (edge_tenant, _, _), relation in self._edges.items():
            if edge_tenant != tenant_id:
                continue
            if relation.source_id not in seeds and relation.target_id not in seeds:
                continue
            source = self._entities[(tenant_id, relation.source_id)]
            target = self._entities[(tenant_id, relation.target_id)]
            output.append(
                GraphEdge(
                    source=source.name,
                    relation=relation.relation,
                    target=target.name,
                    source_entity_id=source.id,
                    target_entity_id=target.id,
                )
            )
            if len(output) >= limit:
                break
        return output

    async def ready(self) -> bool:
        return True

    async def close(self) -> None:
        self._entities.clear()
        self._edges.clear()


class KuzuGraphStore:
    def __init__(self, path: str) -> None:
        self._path = path
        self._database = None
        self._connection = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        await asyncio.to_thread(self._initialize_sync)

    def _initialize_sync(self) -> None:
        import kuzu

        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._database = kuzu.Database(self._path)
        self._connection = kuzu.Connection(self._database)
        self._connection.execute(
            "CREATE NODE TABLE IF NOT EXISTS Entity("
            "id STRING, tenant_id STRING, name STRING, kind STRING, PRIMARY KEY(id))"
        )
        self._connection.execute(
            "CREATE REL TABLE IF NOT EXISTS RELATES_TO(FROM Entity TO Entity, relation STRING)"
        )

    async def merge(
        self,
        tenant_id: str,
        entities: list[ExtractedEntity],
        relations: list[ExtractedRelation],
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(self._merge_sync, tenant_id, entities, relations)

    def _merge_sync(
        self,
        tenant_id: str,
        entities: list[ExtractedEntity],
        relations: list[ExtractedRelation],
    ) -> None:
        assert self._connection is not None
        for entity in entities:
            self._connection.execute(
                "MERGE (e:Entity {id: $id}) "
                "SET e.tenant_id = $tenant_id, e.name = $name, e.kind = $kind",
                {
                    "id": entity.id,
                    "tenant_id": tenant_id,
                    "name": entity.name,
                    "kind": entity.kind,
                },
            )
        for relation in relations:
            self._connection.execute(
                "MATCH (a:Entity {id: $source}), (b:Entity {id: $target}) "
                "MERGE (a)-[r:RELATES_TO]->(b) SET r.relation = $relation",
                {
                    "source": relation.source_id,
                    "target": relation.target_id,
                    "relation": relation.relation,
                },
            )

    async def paths(self, tenant_id: str, entity_ids: list[str], limit: int) -> list[GraphEdge]:
        if not entity_ids:
            return []
        return await asyncio.to_thread(self._paths_sync, tenant_id, set(entity_ids), limit)

    def _paths_sync(self, tenant_id: str, seeds: set[str], limit: int) -> list[GraphEdge]:
        assert self._connection is not None
        result = self._connection.execute(
            "MATCH (a:Entity)-[r:RELATES_TO]->(b:Entity) "
            "WHERE a.tenant_id = $tenant_id AND b.tenant_id = $tenant_id "
            "RETURN a.id, a.name, r.relation, b.id, b.name",
            {"tenant_id": tenant_id},
        )
        output = []
        while result.has_next() and len(output) < limit:
            source_id, source, relation, target_id, target = result.get_next()
            if source_id in seeds or target_id in seeds:
                output.append(
                    GraphEdge(
                        source=source,
                        relation=relation,
                        target=target,
                        source_entity_id=source_id,
                        target_entity_id=target_id,
                    )
                )
        return output

    async def ready(self) -> bool:
        return self._connection is not None

    async def close(self) -> None:
        self._connection = None
        self._database = None
