from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from hydradb.models import JobStatus, SourceType


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class TenantRead(ORMModel):
    id: str
    name: str
    created_at: datetime


class MemoryCreate(BaseModel):
    tenant_id: str
    user_id: str = Field(min_length=1, max_length=200)
    session_id: str | None = Field(default=None, max_length=200)
    content: str = Field(min_length=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class KnowledgeCreate(BaseModel):
    tenant_id: str
    name: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class KnowledgeVersionCreate(BaseModel):
    tenant_id: str
    content: str = Field(min_length=1)


class IngestionAccepted(BaseModel):
    source_id: str
    job_id: str
    status: JobStatus


class JobRead(ORMModel):
    id: str
    tenant_id: str
    source_type: SourceType
    source_id: str
    status: JobStatus
    error: str | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class RetrievalRequest(BaseModel):
    tenant_id: str
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=50)
    source_types: list[Literal["memory", "knowledge"]] | None = None
    semantic_weight: float | None = Field(default=None, ge=0, le=1)
    lexical_weight: float | None = Field(default=None, ge=0, le=1)


class ChunkResult(BaseModel):
    chunk_id: str
    source_type: SourceType
    source_id: str
    content: str
    score: float
    entities: list[dict[str, str]]


class GraphPath(BaseModel):
    source: str
    relation: str
    target: str
    source_entity_id: str
    target_entity_id: str


class RetrievalResponse(BaseModel):
    query: str
    results: list[ChunkResult]
    graph_paths: list[GraphPath]
    took_ms: float


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    checks: dict[str, bool] = Field(default_factory=dict)
