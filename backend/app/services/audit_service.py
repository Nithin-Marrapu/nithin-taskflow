"""
The audit log: record what happened, and read it back for the Activity page.

Recording is one call, `record_event(db, actor, action, summary)`. It only adds the
row to the session, so it is saved in the SAME commit as the change it describes:
the log can never claim something happened that was rolled back.
"""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select

from app.models import AuditEvent, User
from app.services.base import BaseService

# Shown as the actor for things Kairo does by itself.
SYSTEM_NAMES = {"nutanix": "Prism Central"}


def record_event(
    db,
    actor: User | None,
    action: str,
    summary: str,
    target_type: str | None = None,
    target_id: int | None = None,
    actor_name: str | None = None,
) -> None:
    """
    Add one line to the audit log (saved with the caller's next commit).

    action:     "<area>.<what>", e.g. "task.created". The area becomes the category.
    actor:      the person who did it, or None for the system.
    actor_name: override the name shown (e.g. the email typed in a failed login).
    """
    category = action.split(".", 1)[0]
    name = actor_name or (actor.full_name if actor else SYSTEM_NAMES.get(category, "System"))
    db.add(
        AuditEvent(
            actor_id=actor.id if actor else None,
            actor_name=name[:100],
            action=action[:40],
            category=category[:20],
            summary=summary[:255],
            target_type=target_type,
            target_id=target_id,
        )
    )


class AuditService(BaseService):
    """Read the audit log with filters (admins only: checked by the route)."""

    def list_events(
        self,
        actor_id: int | None = None,
        category: str | None = None,
        search: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        """Newest first. Returns (one page of events, total matching)."""
        query = select(AuditEvent)
        if actor_id is not None:
            query = query.where(AuditEvent.actor_id == actor_id)
        if category:
            query = query.where(AuditEvent.category == category)
        if search:
            query = query.where(func.lower(AuditEvent.summary).contains(search.lower()))
        if date_from:
            query = query.where(AuditEvent.created_at >= _start_of(date_from))
        if date_to:
            query = query.where(AuditEvent.created_at < _start_of(date_to + timedelta(days=1)))

        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        page = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(page)), total

    def category_counts(self) -> dict[str, int]:
        """How many events each area has (for the filter chips)."""
        rows = self.db.execute(select(AuditEvent.category, func.count()).group_by(AuditEvent.category)).all()
        return {category: count for category, count in rows}


def _start_of(day: date) -> datetime:
    """Midnight UTC at the start of a day (timestamps are stored in UTC)."""
    return datetime.combine(day, time.min, tzinfo=UTC)
