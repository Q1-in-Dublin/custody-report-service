"""add custodian to documents

Revision ID: 5a80986fb72a
Revises: 438ab54d7d2f
Create Date: 2026-12-10 13:47:13.720366

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5a80986fb72a"
down_revision: str | Sequence[str] | None = "438ab54d7d2f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("custodian", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("documents", "custodian")
