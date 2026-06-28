"""Add event_time to memories and chunks."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260627_0002"
down_revision: str | None = "20260627_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("memories", sa.Column("event_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("chunks", sa.Column("event_time", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("chunks", "event_time")
    op.drop_column("memories", "event_time")
