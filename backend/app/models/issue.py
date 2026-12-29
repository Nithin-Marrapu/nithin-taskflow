"""
Issue tracking: problems raised inside a project (bugs, blockers, risks).

Tables:
    issues          one row per issue: what, how bad, who raised it, who fixes it, where it stands
    issue_comments  the discussion on an issue
    issue_events    the issue's history (raised, assigned, status changes, edits)

Lifecycle (see ISSUE_TRANSITIONS):
    open → in_progress → resolved → closed
    plus: resolved/closed → open (reopen), in_progress → open, open → resolved or closed
"""

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, enum_type, utcnow

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.task import Task
    from app.models.user import User


class IssueSeverity(enum.StrEnum):
    """How bad the issue is."""

    LOW = "low"  # cosmetic, a workaround exists
    MEDIUM = "medium"  # something doesn't work as it should
    HIGH = "high"  # blocks work for someone
    CRITICAL = "critical"  # production down, data at risk


class IssueStatus(enum.StrEnum):
    """Where the issue stands."""

    OPEN = "open"  # raised, nobody has started
    IN_PROGRESS = "in_progress"  # someone is fixing it
    RESOLVED = "resolved"  # fixed, waiting for the reporter to confirm
    CLOSED = "closed"  # confirmed done (or won't fix)


# Which status can follow which. Anything else is refused with a clear message.
ISSUE_TRANSITIONS: dict[IssueStatus, set[IssueStatus]] = {
    IssueStatus.OPEN: {IssueStatus.IN_PROGRESS, IssueStatus.RESOLVED, IssueStatus.CLOSED},
    IssueStatus.IN_PROGRESS: {IssueStatus.OPEN, IssueStatus.RESOLVED},
    IssueStatus.RESOLVED: {IssueStatus.CLOSED, IssueStatus.OPEN},  # open again = reopen
    IssueStatus.CLOSED: {IssueStatus.OPEN},  # reopen
}


class Issue(TimestampMixin, Base):
    """One issue raised in a project, optionally about one task."""

    __tablename__ = "issues"
    __table_args__ = (
        CheckConstraint("title <> ''", name="ck_issues_title_not_empty"),
        # The issue list filters by project and status all the time.
        Index("ix_issues_project_status", "project_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    # Optional link to the task the issue is about. SET NULL keeps the issue if the task is deleted.
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), index=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[IssueSeverity] = mapped_column(
        enum_type(IssueSeverity), default=IssueSeverity.MEDIUM, nullable=False
    )
    status: Mapped[IssueStatus] = mapped_column(
        enum_type(IssueStatus), default=IssueStatus.OPEN, nullable=False, index=True
    )

    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped["Project"] = relationship()
    task: Mapped["Task | None"] = relationship()
    reporter: Mapped["User | None"] = relationship(foreign_keys=[reporter_id])
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assignee_id])
    comments: Mapped[list["IssueComment"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list["IssueEvent"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", passive_deletes=True
    )

    # ----- Read-only helpers (used by the API responses) -----
    @property
    def project_name(self) -> str:
        return self.project.name

    @property
    def project_is_archived(self) -> bool:
        """Issues of an archived project are read-only."""
        return self.project.is_archived

    @property
    def task_title(self) -> str | None:
        return self.task.title if self.task else None

    @property
    def is_open(self) -> bool:
        """Still needs work (open or in progress)."""
        return self.status in (IssueStatus.OPEN, IssueStatus.IN_PROGRESS)

    def __repr__(self) -> str:
        return f"<Issue {self.id} {self.title!r} {self.status}>"


class IssueComment(Base):
    """One comment in an issue's discussion."""

    __tablename__ = "issue_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True, nullable=False)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    issue: Mapped["Issue"] = relationship(back_populates="comments")
    author: Mapped["User | None"] = relationship()

    @property
    def author_name(self) -> str | None:
        return self.author.full_name if self.author else None


class IssueEvent(Base):
    """One line in an issue's history, e.g. "Ravi moved it from Open to In progress"."""

    __tablename__ = "issue_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True, nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(30), nullable=False)  # created, status, assigned, updated
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    issue: Mapped["Issue"] = relationship(back_populates="events")
