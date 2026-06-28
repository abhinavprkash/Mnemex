import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from hydradb.adapters.embedding import HashingEmbedder
from hydradb.adapters.extraction import RuleBasedGraphExtractor
from hydradb.adapters.graph import KuzuGraphStore, MemoryGraphStore
from hydradb.adapters.vector import MemoryVectorStore, QdrantVectorStore
from hydradb.api.routes import router
from hydradb.chunking import TextChunker
from hydradb.config import Settings, get_settings
from hydradb.db import Base, create_engine, create_session_factory
from hydradb.runtime import Runtime
from hydradb.services.ingestion import IngestionService
from hydradb.services.retrieval import RetrievalService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.database_url.startswith("sqlite"):
            path = settings.database_url.rsplit("///", 1)[-1]
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(settings.database_url)
        sessions = create_session_factory(engine)
        embedder = HashingEmbedder(settings.embedding_dimension)
        vectors = (
            QdrantVectorStore(
                settings.qdrant_url,
                settings.qdrant_collection,
                settings.embedding_dimension,
            )
            if settings.vector_backend == "qdrant"
            else MemoryVectorStore()
        )
        graph = (
            KuzuGraphStore(settings.kuzu_path)
            if settings.graph_backend == "kuzu"
            else MemoryGraphStore()
        )
        await vectors.initialize()
        await graph.initialize()
        if settings.app_env != "production":
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)

        ingestion = IngestionService(
            sessions,
            TextChunker(settings.chunk_size, settings.chunk_overlap),
            embedder,
            RuleBasedGraphExtractor(),
            vectors,
            graph,
        )
        retrieval = RetrievalService(
            sessions,
            embedder,
            vectors,
            graph,
            settings.retrieval_semantic_weight,
            settings.retrieval_lexical_weight,
        )
        app.state.runtime = Runtime(
            engine=engine,
            sessions=sessions,
            embedder=embedder,
            vectors=vectors,
            graph=graph,
            ingestion=ingestion,
            retrieval=retrieval,
        )
        app.state.settings = settings
        yield
        await vectors.close()
        await graph.close()
        await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Graph-aware memory and retrieval for AI agents.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
