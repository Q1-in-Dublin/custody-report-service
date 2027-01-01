"""create review_items table

Revision ID: 90b2b5e3819a
Revises: 9774734977a9
Create Date: 2027-01-01 10:41:37.507423

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "90b2b5e3819a"
down_revision: str | Sequence[str] | None = "9774734977a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "review_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id"), nullable=False),
        # As the model read them, so they can be missing or malformed.
        sa.Column("custodian", sa.Text, nullable=True),
        sa.Column("valuation_date", sa.Text, nullable=True),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("rows", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="review_items_status_check",
        ),
    )


def downgrade() -> None:
    op.drop_table("review_items")
