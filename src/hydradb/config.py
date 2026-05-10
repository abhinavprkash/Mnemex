from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "HydraDB OSS"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///./data/hydradb.db"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "hydradb_chunks"
    vector_backend: Literal["memory", "qdrant"] = "memory"
    kuzu_path: str = "./data/graph"
    graph_backend: Literal["memory", "kuzu"] = "memory"
    embedding_dimension: int = 256
    ingestion_inline: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]
    chunk_size: int = 900
    chunk_overlap: int = 120
    retrieval_semantic_weight: float = 0.6
    retrieval_lexical_weight: float = 0.4

    @field_validator("database_url")
    @classmethod
    def normalize_postgres_scheme(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
