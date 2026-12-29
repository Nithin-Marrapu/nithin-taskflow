"""project archive

Adds projects.archived_at and projects.archived_by_id: an archived project is kept with all its
tasks, hidden from the active lists and read-only until it is restored.

Revision ID: 3f8a6d2c5b71
Revises: 7c1e2b9d4a10
Created: 2026-12-29 17:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Alembic uses these to know the order of migrations.
revision: str = "3f8a6d2c5b71"
down_revision: str | None = "7c1e2b9d4a10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this change to the database."""
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("archived_by_id", sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f("ix_projects_archived_at"), ["archived_at"], unique=False)
        batch_op.create_foreign_key(
            "fk_projects_archived_by_id_users", "users", ["archived_by_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    """Undo this change."""
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_constraint("fk_projects_archived_by_id_users", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_projects_archived_at"))
        batch_op.drop_column("archived_by_id")
        batch_op.drop_column("archived_at")
