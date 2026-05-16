import hashlib
import re
from dataclasses import dataclass
from typing import Protocol

ENTITY_PATTERN = re.compile(r"\b(?:[A-Z][A-Za-z0-9'-]+(?:\s+[A-Z][A-Za-z0-9'-]+){0,3})\b")


@dataclass(frozen=True)
class ExtractedEntity:
    id: str
    name: str
    kind: str = "entity"


@dataclass(frozen=True)
class ExtractedRelation:
    source_id: str
    target_id: str
    relation: str


@dataclass(frozen=True)
class GraphExtraction:
    entities: list[ExtractedEntity]
    relations: list[ExtractedRelation]


class GraphExtractor(Protocol):
    async def extract(self, tenant_id: str, text: str) -> GraphExtraction: ...


class RuleBasedGraphExtractor:
    """Conservative no-key baseline that links named phrases co-occurring in a sentence."""

    async def extract(self, tenant_id: str, text: str) -> GraphExtraction:
        by_name: dict[str, ExtractedEntity] = {}
        relations: dict[tuple[str, str], ExtractedRelation] = {}

        for sentence in re.split(r"(?<=[.!?])\s+", text):
            names = []
            for match in ENTITY_PATTERN.finditer(sentence):
                name = match.group(0).strip()
                if name.casefold() in {"the", "this", "that"}:
                    continue
                entity = by_name.setdefault(
                    name.casefold(),
                    ExtractedEntity(id=self._id(tenant_id, name), name=name),
                )
                names.append(entity)
            for source, target in zip(names, names[1:], strict=False):
                if source.id != target.id:
                    key = (source.id, target.id)
                    relations[key] = ExtractedRelation(
                        source_id=source.id,
                        target_id=target.id,
                        relation="CO_OCCURS_WITH",
                    )

        return GraphExtraction(list(by_name.values()), list(relations.values()))

    @staticmethod
    def _id(tenant_id: str, name: str) -> str:
        value = f"{tenant_id}:{name.casefold()}".encode()
        return hashlib.sha256(value).hexdigest()[:32]
