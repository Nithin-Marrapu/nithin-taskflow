"""
Shared pieces used by every model: enums, timestamp columns and an enum column helper.
"""

import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> datetime:
    """Current time in UTC. All timestamps are stored in UTC to avoid time-zone confusion."""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Enums: the fixed set of allowed values for some columns.
# Inheriting from `str` lets them be sent and received as plain strings in JSON.
# ---------------------------------------------------------------------------
class UserRole(str, enum.Enum):
    """What a user is allowed to do."""
    ADMIN = "admin"        # manages projects, tasks and employees
    EMPLOYEE = "employee"  # works on tasks assigned to them


class ProjectStatus(str, enum.Enum):
    """Where a project stands overall."""
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"


class TaskStatus(str, enum.Enum):
    """The three stages a task moves through."""
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TaskPriority(str, enum.Enum):
    """How urgent a task is."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def enum_type(enum_class: type[enum.Enum]) -> SAEnum:
    """
    Build a database column type for an enum that works on every database.

    `native_enum=False` stores the value as a short VARCHAR plus a CHECK
    constraint instead of a database-specific ENUM type. That keeps the same
    schema working on PostgreSQL, MySQL and SQLite.
    `values_callable` stores the readable value ("in_progress") instead of
    the Python name ("IN_PROGRESS").
    """
    return SAEnum(
        enum_class,
        native_enum=False,
        length=20,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )


class TimestampMixin:
    """Adds `created_at` and `updated_at` columns, filled in automatically."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
