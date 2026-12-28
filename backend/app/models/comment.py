"""
The `task_comments` table: a discussion thread on each task.

Comments can mention people with @name (e.g. "@Ravi can you check this?").
Mentioned people get a notification.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import utcnow

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.user import User


class TaskComment(Base):
    """One comment written on a task."""

    __tablename__ = "task_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False)
    # SET NULL: if the author is ever removed, their comments stay (shown without a name).
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    task: Mapped["Task"] = relationship(back_populates="comments")
    author: Mapped["User | None"] = relationship()

    @property
    def author_name(self) -> str | None:
        """Name of the person who wrote the comment (None if they were removed)."""
        return self.author.full_name if self.author else None
