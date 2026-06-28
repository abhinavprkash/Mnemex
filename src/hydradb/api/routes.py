from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hydradb.api.dependencies import get_runtime, get_session
from hydradb.config import Settings
from hydradb.models import (
    IngestionJob,
    Knowledge,
    KnowledgeVersion,
    Memory,
    SourceType,
    Tenant,
)
from hydradb.runtime import Runtime
from hydradb.schemas import (
    HealthResponse,
    IngestionAccepted,
    JobRead,
    KnowledgeCreate,
    KnowledgeVersionCreate,
    MemoryCreate,
    RetrievalRequest,
    RetrievalResponse,
    TenantCreate,
    TenantRead,
)

router = APIRouter()
SessionDep = Annotated[AsyncSession, Depends(get_session)]
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


async def require_tenant(session: AsyncSession, tenant_id: str) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    return tenant


async def dispatch_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    runtime: Runtime,
    settings: Settings,
) -> None:
    if settings.ingestion_inline:
        await runtime.ingestion.process(job_id)
    else:
        background_tasks.add_task(runtime.ingestion.process, job_id)


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="hydradb-oss")


@router.get("/ready", response_model=HealthResponse, tags=["system"])
async def ready(
    runtime: RuntimeDep,
) -> HealthResponse:
    checks = {"database": False, "vectors": False, "graph": False}
    try:
        async with runtime.sessions() as session:
            await session.execute(text("SELECT 1"))
            checks["database"] = True
    except Exception:
        pass
    checks["vectors"] = await runtime.vectors.ready()
    checks["graph"] = await runtime.graph.ready()
    return HealthResponse(
        status="ok" if all(checks.values()) else "degraded",
        service="hydradb-oss",
        checks=checks,
    )


@router.post(
    "/v1/tenants",
    response_model=TenantRead,
    status_code=status.HTTP_201_CREATED,
    tags=["tenants"],
)
async def create_tenant(
    body: TenantCreate,
    session: SessionDep,
) -> Tenant:
    tenant = Tenant(name=body.name)
    session.add(tenant)
    await session.commit()
    await session.refresh(tenant)
    return tenant


@router.post(
    "/v1/memories",
    response_model=IngestionAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["memories"],
)
async def create_memory(
    body: MemoryCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: SessionDep,
    runtime: RuntimeDep,
) -> IngestionAccepted:
    await require_tenant(session, body.tenant_id)
    memory = Memory(**body.model_dump())
    session.add(memory)
    await session.flush()
    job = IngestionJob(
        tenant_id=body.tenant_id,
        source_type=SourceType.memory,
        source_id=memory.id,
        parent_id=memory.id,
    )
    session.add(job)
    await session.commit()
    await dispatch_job(job.id, background_tasks, runtime, request.app.state.settings)
    if request.app.state.settings.ingestion_inline:
        await session.refresh(job)
    return IngestionAccepted(source_id=memory.id, job_id=job.id, status=job.status)


@router.post(
    "/v1/knowledge",
    response_model=IngestionAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["knowledge"],
)
async def create_knowledge(
    body: KnowledgeCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: SessionDep,
    runtime: RuntimeDep,
) -> IngestionAccepted:
    await require_tenant(session, body.tenant_id)
    knowledge = Knowledge(
        tenant_id=body.tenant_id,
        name=body.name,
        attributes=body.attributes,
    )
    session.add(knowledge)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="knowledge name already exists") from exc
    version = KnowledgeVersion(
        tenant_id=body.tenant_id,
        knowledge_id=knowledge.id,
        version=1,
        content=body.content,
    )
    session.add(version)
    await session.flush()
    job = IngestionJob(
        tenant_id=body.tenant_id,
        source_type=SourceType.knowledge,
        source_id=version.id,
        parent_id=knowledge.id,
    )
    session.add(job)
    await session.commit()
    await dispatch_job(job.id, background_tasks, runtime, request.app.state.settings)
    if request.app.state.settings.ingestion_inline:
        await session.refresh(job)
    return IngestionAccepted(source_id=knowledge.id, job_id=job.id, status=job.status)


@router.post(
    "/v1/knowledge/{knowledge_id}/versions",
    response_model=IngestionAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["knowledge"],
)
async def create_knowledge_version(
    knowledge_id: str,
    body: KnowledgeVersionCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: SessionDep,
    runtime: RuntimeDep,
) -> IngestionAccepted:
    knowledge = await session.get(Knowledge, knowledge_id)
    if knowledge is None or knowledge.tenant_id != body.tenant_id:
        raise HTTPException(status_code=404, detail="knowledge not found")
    current = await session.scalar(
        select(func.max(KnowledgeVersion.version)).where(
            KnowledgeVersion.knowledge_id == knowledge_id
        )
    )
    version = KnowledgeVersion(
        tenant_id=body.tenant_id,
        knowledge_id=knowledge_id,
        version=(current or 0) + 1,
        content=body.content,
    )
    session.add(version)
    await session.flush()
    job = IngestionJob(
        tenant_id=body.tenant_id,
        source_type=SourceType.knowledge,
        source_id=version.id,
        parent_id=knowledge.id,
    )
    session.add(job)
    await session.commit()
    await dispatch_job(job.id, background_tasks, runtime, request.app.state.settings)
    if request.app.state.settings.ingestion_inline:
        await session.refresh(job)
    return IngestionAccepted(source_id=knowledge.id, job_id=job.id, status=job.status)


@router.get("/v1/jobs/{job_id}", response_model=JobRead, tags=["ingestion"])
async def get_job(
    job_id: str,
    tenant_id: str,
    session: SessionDep,
) -> IngestionJob:
    job = await session.get(IngestionJob, job_id)
    if job is None or job.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@router.post("/v1/retrieve", response_model=RetrievalResponse, tags=["retrieval"])
async def retrieve(
    body: RetrievalRequest,
    session: SessionDep,
    runtime: RuntimeDep,
) -> RetrievalResponse:
    await require_tenant(session, body.tenant_id)
    if body.semantic_weight == 0 and body.lexical_weight == 0:
        raise HTTPException(status_code=422, detail="retrieval weights cannot both be zero")
    return await runtime.retrieval.retrieve(body)
