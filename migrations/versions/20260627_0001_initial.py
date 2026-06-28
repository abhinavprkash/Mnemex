"""Initial tenant, source, chunk, and job schema."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260627_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

source_type = postgresql.ENUM("memory", "knowledge", name="sourcetype", create_type=False)
job_status = postgresql.ENUM(
    "pending", "processing", "ready", "failed", name="jobstatus", create_type=False
)


def timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        source_type.create(bind, checkfirst=True)
        job_status.create(bind, checkfirst=True)
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        *timestamps(),
    )
    op.create_table(
        "knowledge",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("tenant_id", "name", name="uq_knowledge_tenant_name"),
    )
    op.create_index("ix_knowledge_tenant_id", "knowledge", ["tenant_id"])
    op.create_table(
        "memories",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(200), nullable=False),
        sa.Column("session_id", sa.String(200)),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_memories_tenant_id", "memories", ["tenant_id"])
    op.create_index("ix_memories_tenant_user", "memories", ["tenant_id", "user_id"])
    op.create_table(
        "knowledge_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "knowledge_id",
            sa.String(36),
            sa.ForeignKey("knowledge.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("knowledge_id", "version", name="uq_knowledge_version"),
    )
    op.create_index("ix_knowledge_versions_tenant_id", "knowledge_versions", ["tenant_id"])
    op.create_index("ix_knowledge_versions_knowledge_id", "knowledge_versions", ["knowledge_id"])
    op.create_table(
        "chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("parent_id", sa.String(36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("entities", sa.JSON(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint(
            "source_type", "source_id", "position", name="uq_source_chunk_position"
        ),
    )
    op.create_index("ix_chunks_tenant_id", "chunks", ["tenant_id"])
    op.create_index("ix_chunks_tenant_source", "chunks", ["tenant_id", "source_type", "source_id"])
    if bind.dialect.name == "postgresql":
        op.create_index(
            "ix_chunks_fts",
            "chunks",
            [sa.text("to_tsvector('english', content)")],
            postgresql_using="gin",
            postgresql_where=sa.text("content IS NOT NULL"),
        )
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.String(36),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("parent_id", sa.String(36), nullable=False),
        sa.Column("status", job_status, nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_ingestion_jobs_tenant_id", "ingestion_jobs", ["tenant_id"])
    op.create_index("ix_jobs_tenant_status", "ingestion_jobs", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_table("ingestion_jobs")
    op.drop_table("chunks")
    op.drop_table("knowledge_versions")
    op.drop_table("memories")
    op.drop_table("knowledge")
    op.drop_table("tenants")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        job_status.drop(bind, checkfirst=True)
        source_type.drop(bind, checkfirst=True)
