"""add enqueued_at to jobs

Revision ID: d3a4fffa30c8
Revises: 49698da82bea
Create Date: 2026-12-22 20:32:17.467162

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d3a4fffa30c8"
down_revision: str | Sequence[str] | None = "49698da82bea"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("jobs", "enqueued_at")
