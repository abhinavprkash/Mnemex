from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from hydradb.adapters.embedding import Embedder
from hydradb.adapters.graph import GraphStore
from hydradb.adapters.vector import VectorStore
from hydradb.services.ingestion import IngestionService
from hydradb.services.retrieval import RetrievalService


@dataclass
class Runtime:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    embedder: Embedder
    vectors: VectorStore
    graph: GraphStore
    ingestion: IngestionService
    retrieval: RetrievalService
