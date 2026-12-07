"""baseline: schema created by sql/ init scripts
Empty on purpose. Tables, constraints and seed data are created by the
sql/ files that docker compose runs on an empty volume. Changes after
this revision are Alembic migrations.
Revision ID: bab169a05e93
Revises:
Create Date: 2026-12-07 08:45:37.984236

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "bab169a05e93"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
