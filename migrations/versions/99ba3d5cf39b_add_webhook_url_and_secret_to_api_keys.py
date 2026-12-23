"""add webhook url and secret to api_keys

Revision ID: 99ba3d5cf39b
Revises: d3a4fffa30c8
Create Date: 2026-12-23 20:02:31.223997

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "99ba3d5cf39b"
down_revision: str | Sequence[str] | None = "d3a4fffa30c8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "api_keys",
        sa.Column("webhook_url", sa.Text, nullable=True),
    )
    op.add_column(
        "api_keys",
        sa.Column("webhook_secret", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("api_keys", "webhook_secret")
    op.drop_column("api_keys", "webhook_url")
