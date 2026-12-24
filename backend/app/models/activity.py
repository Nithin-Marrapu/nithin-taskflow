"""
The `task_activities` table: a history of what happened to each task.

Every create, status change, re-assignment or edit adds one row, so anyone can
see who changed what and when (an audit trail).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import utcnow

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.user import User


class TaskActivity(Base):
    """One entry in a task's history, e.g. 'Ravi moved it from To Do to In Progress'."""

    __tablename__ = "task_activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Short machine-friendly code, e.g. "created", "status_changed", "assigned", "updated".
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    # Human-readable sentence shown in the UI.
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    task: Mapped["Task"] = relationship(back_populates="activities")
    actor: Mapped["User | None"] = relationship()

    @property
    def actor_name(self) -> str | None:
        """Name of the person who made the change (None if they were removed)."""
        return self.actor.full_name if self.actor else None
