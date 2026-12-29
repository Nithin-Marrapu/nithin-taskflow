"""The `projects` table: a project groups related tasks."""

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import ProjectStatus, TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.user import User


class Project(TimestampMixin, Base):
    """A project that groups related tasks."""

    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Unique so two projects can't share a name and be confused in the UI.
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProjectStatus] = mapped_column(
        enum_type(ProjectStatus), default=ProjectStatus.ACTIVE, nullable=False
    )
    deadline: Mapped[date | None] = mapped_column(Date)

    # Who created the project. If that user is ever removed, keep the project (SET NULL).
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])

    # Archive: the project is kept (with all its tasks) but hidden from active lists and made read-only.
    # Both are empty while the project is active; restoring clears them again.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    archived_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    archived_by: Mapped["User | None"] = relationship(foreign_keys=[archived_by_id])

    # Deleting a project deletes its tasks too: a task cannot exist without a project.
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_archived(self) -> bool:
        """True while the project is in the archive."""
        return self.archived_at is not None

    def __repr__(self) -> str:
        """Short text shown when printing a project while debugging."""
        return f"<Project id={self.id} name={self.name!r}>"
