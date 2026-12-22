"""add run_after to jobs

Revision ID: 08fa908d0556
Revises: 5531857c16c6
Create Date: 2026-12-20 19:46:21.268009

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "08fa908d0556"
down_revision: str | Sequence[str] | None = "5531857c16c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("jobs", "run_after")
