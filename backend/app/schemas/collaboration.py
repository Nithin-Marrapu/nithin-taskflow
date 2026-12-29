"""Schemas for comments and notifications."""

from datetime import datetime

from pydantic import Field

from app.models import NotificationKind
from app.schemas.common import ApiModel


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------
class CommentCreate(ApiModel):
    """A new comment. Mention people with @firstname, e.g. "@Ravi please check"."""

    body: str = Field(min_length=1, max_length=2000)


class CommentOut(ApiModel):
    """A comment as shown in the task's discussion."""

    id: int
    task_id: int
    author_id: int | None
    author_name: str | None
    body: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
class NotificationOut(ApiModel):
    """One message in the bell."""

    id: int
    kind: NotificationKind
    message: str
    task_id: int | None
    issue_id: int | None = None
    is_read: bool
    created_at: datetime


class NotificationList(ApiModel):
    """What the bell needs: the latest messages and how many are unread."""

    items: list[NotificationOut]
    unread_count: int
