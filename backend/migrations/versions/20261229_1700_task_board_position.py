"""task board position

Adds tasks.position: the order of a card inside its Kanban column, plus an index for reading a
column in order. Existing tasks are numbered per project and status, oldest first.
The new "review" status needs no schema change (statuses are stored as short text).

Revision ID: 7c1e2b9d4a10
Revises: 49a91c0cf3aa
Created: 2026-12-29 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Alembic uses these to know the order of migrations.
revision: str = "7c1e2b9d4a10"
down_revision: str | None = "49a91c0cf3aa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column, number existing cards, then add the index."""
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("position", sa.Integer(), server_default="0", nullable=False))

    # Number existing tasks 0, 1, 2... inside each (project, status) column, oldest first.
    # Done in Python so the same code works on PostgreSQL, MySQL and SQLite.
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, project_id, status FROM tasks ORDER BY project_id, status, id")).all()
    next_position: dict[tuple, int] = {}
    for task_id, project_id, status in rows:
        key = (project_id, status)
        position = next_position.get(key, 0)
        connection.execute(sa.text("UPDATE tasks SET position = :p WHERE id = :i"), {"p": position, "i": task_id})
        next_position[key] = position + 1

    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.create_index("ix_tasks_board_order", ["project_id", "status", "position"], unique=False)


def downgrade() -> None:
    """Undo this change."""
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_index("ix_tasks_board_order")
        batch_op.drop_column("position")
