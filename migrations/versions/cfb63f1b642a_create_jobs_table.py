"""create jobs table

Revision ID: cfb63f1b642a
Revises: 16ad27ba05cd
Create Date: 2026-12-15 08:22:12.817454

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cfb63f1b642a"
down_revision: str | Sequence[str] | None = "16ad27ba05cd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("sha256", sa.CHAR(64), nullable=False, unique=True),
        sa.Column("custodian", sa.Text, nullable=False),
        sa.Column("filename", sa.Text, nullable=False),
        sa.Column("storage_key", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column(
            "document_id",
            sa.Integer,
            sa.ForeignKey("documents.id"),
            nullable=True,
        ),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending','processing','done','failed')",
            name="jobs_status_check",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("jobs")
