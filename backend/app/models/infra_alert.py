"""
The `infra_alerts` table: Nutanix Prism Central alerts that Kairo has seen.

Each alert is turned into a task once. This table remembers which task belongs
to which alert (so the same alert never creates two tasks) and whether Prism
says it is still open or already resolved.
"""

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import enum_type, utcnow

if TYPE_CHECKING:
    from app.models.task import Task


class AlertSeverity(enum.StrEnum):
    """How bad Prism says the alert is. Decides the task priority."""

    CRITICAL = "critical"  # → high priority task
    WARNING = "warning"  # → medium
    INFO = "info"  # → low


class AlertState(enum.StrEnum):
    """Whether Prism still reports the problem."""

    OPEN = "open"
    RESOLVED = "resolved"


class InfraAlert(Base):
    """One Prism Central alert and the Kairo task created for it."""

    __tablename__ = "infra_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Prism's own id for the alert (extId). Unique, so one alert = one task.
    external_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(enum_type(AlertSeverity), nullable=False)
    entity: Mapped[str | None] = mapped_column(String(150))  # what it's about, e.g. "Host NX-02" or "VM web-01"
    state: Mapped[AlertState] = mapped_column(enum_type(AlertState), default=AlertState.OPEN, nullable=False)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped["Task | None"] = relationship()
