"""Schemas for the audit log (the Activity page)."""

from datetime import datetime

from app.schemas.common import ApiModel


class AuditEventOut(ApiModel):
    """One line of the audit log."""

    id: int
    actor_id: int | None
    actor_name: str
    action: str  # e.g. "task.status_changed"
    category: str  # e.g. "task"
    summary: str
    target_type: str | None
    target_id: int | None
    created_at: datetime


class AuditPage(ApiModel):
    """A page of events, the total matching, and how many events each area has."""

    items: list[AuditEventOut]
    total: int
    categories: dict[str, int]
