"""
The `notifications` table: the messages behind the 🔔 bell.

A notification belongs to one user and is created when something happens that
they should know about: a task assigned to them, a task due soon or overdue,
a comment mentioning them, or (for admins) an employee finishing a task.
"""

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import enum_type, utcnow

if TYPE_CHECKING:
    from app.models.task import Task


class NotificationKind(enum.StrEnum):
    """Why the notification was sent (the frontend picks an icon from this)."""

    ASSIGNED = "assigned"  # a task was assigned to you
    UNASSIGNED = "unassigned"  # a task you had was given to someone else (or nobody)
    STATUS_CHANGED = "status_changed"  # an employee moved a task (sent to admins)
    COMMENT = "comment"  # someone commented on your task
    MENTION = "mention"  # someone @mentioned you in a comment
    DUE_SOON = "due_soon"  # your task is due today or tomorrow
    OVERDUE = "overdue"  # your task's due date has passed
    PROJECT_ADDED = "project_added"  # an admin added you to a project
    ISSUE_CREATED = "issue_created"  # an issue was raised in a project you're in
    ISSUE_ASSIGNED = "issue_assigned"  # an issue was assigned to you
    ISSUE_STATUS = "issue_status"  # an issue you raised or own changed status
    ISSUE_COMMENT = "issue_comment"  # someone commented on an issue you raised or own


class Notification(Base):
    """One message for one user."""

    __tablename__ = "notifications"
    # The bell asks "my unread notifications, newest first" all the time, so index it.
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[NotificationKind] = mapped_column(enum_type(NotificationKind), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    # The task it is about, if any. SET NULL keeps the notification if the task is deleted.
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    # Or the issue it is about (issue notifications).
    issue_id: Mapped[int | None] = mapped_column(ForeignKey("issues.id", ondelete="SET NULL"))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    task: Mapped["Task | None"] = relationship()
