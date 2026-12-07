"""add index on holdings.valuation_date

Revision ID: 1677f54e0ba1
Revises: bab169a05e93
Create Date: 2026-12-07 08:49:14.398043

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1677f54e0ba1"
down_revision: str | Sequence[str] | None = "bab169a05e93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_holdings_valuation_date", "holdings", ["valuation_date"])


def downgrade() -> None:
    op.drop_index("ix_holdings_valuation_date", table_name="holdings")
