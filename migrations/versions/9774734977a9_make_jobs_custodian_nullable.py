"""make jobs custodian nullable

Revision ID: 9774734977a9
Revises: acca429af113
Create Date: 2026-12-30 08:02:03.934415

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9774734977a9"
down_revision: str | Sequence[str] | None = "acca429af113"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("jobs", "custodian", nullable=True)


def downgrade() -> None:
    op.alter_column("jobs", "custodian", nullable=False)
