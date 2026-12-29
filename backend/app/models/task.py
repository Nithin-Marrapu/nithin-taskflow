"""The `tasks` table: a piece of work inside a project, optionally assigned to an employee."""

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TaskPriority, TaskStatus, TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.models.activity import TaskActivity
    from app.models.comment import TaskComment
    from app.models.project import Project
    from app.models.user import User


class Task(TimestampMixin, Base):
    """A piece of work inside a project, with status, priority, due date and assignee."""

    __tablename__ = "tasks"
    __table_args__ = (
        # A task must always have a real title (empty strings are refused by the database too).
        CheckConstraint("title <> ''", name="ck_tasks_title_not_empty"),
        # Speeds up the most common query: "tasks in project X with status Y".
        Index("ix_tasks_project_status", "project_id", "status"),
        # The Kanban board reads one column at a time in card order.
        Index("ix_tasks_board_order", "project_id", "status", "position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TaskStatus] = mapped_column(
        enum_type(TaskStatus), default=TaskStatus.TODO, index=True, nullable=False
    )
    priority: Mapped[TaskPriority] = mapped_column(enum_type(TaskPriority), default=TaskPriority.MEDIUM, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Order of the card inside its Kanban column (0 = top). Only compared within one project + status.
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    # Assigned employee. If the user is removed, the task stays but becomes unassigned.
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    project: Mapped["Project"] = relationship(back_populates="tasks")
    assignee: Mapped["User | None"] = relationship(back_populates="assigned_tasks", foreign_keys=[assignee_id])
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])
    activities: Mapped[list["TaskActivity"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )
    comments: Mapped[list["TaskComment"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )

    # ----- Read-only helpers (used by the API responses) -----
    @property
    def project_name(self) -> str:
        """Name of the project this task belongs to (shown in task lists)."""
        return self.project.name

    @property
    def project_is_archived(self) -> bool:
        """True when the task's project is archived (the task is then read-only)."""
        return self.project.is_archived

    @property
    def is_overdue(self) -> bool:
        """A task is overdue if it has a due date in the past and is not completed yet."""
        return self.due_date is not None and self.status != TaskStatus.COMPLETED and self.due_date < date.today()

    def __repr__(self) -> str:
        """Short text shown when printing a task while debugging."""
        return f"<Task id={self.id} title={self.title!r} status={self.status.value}>"
