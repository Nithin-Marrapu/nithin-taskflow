"""
The `audit_events` table: one line for everything important that happens in Kairo.

Task history (`task_activities`) belongs to one task. This table is the
company-wide log an admin reads to answer "who did what, and when?": logins
(including failed ones), people, projects, tasks, comments and Nutanix events.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import utcnow


class AuditEvent(Base):
    """One thing that happened, e.g. 'Ravi moved "Patch hosts" from To Do to In Progress'."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Who did it. Empty for the system (e.g. Prism Central) or an unknown login attempt.
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    # The name at the time, kept even if the person is later renamed or removed.
    actor_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # "<area>.<what>", e.g. "task.status_changed", "auth.login_failed", "nutanix.runbook_run".
    action: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    # The area alone ("task", "auth", ...) so the page can filter quickly.
    category: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    # The sentence shown on the Activity page.
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    # What it was about, so the page can link to it (e.g. "task", 42).
    target_type: Mapped[str | None] = mapped_column(String(20))
    target_id: Mapped[int | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
