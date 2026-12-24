"""The `users` table: everyone who can log in, admins and employees alike."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UserRole, enum_type

if TYPE_CHECKING:  # imported only for type hints, avoids circular imports
    from app.models.task import Task


class User(TimestampMixin, Base):
    """Anyone who can log in: an admin or an employee."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole), default=UserRole.EMPLOYEE, nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(100))
    # Deactivated users cannot log in, but their history (tasks, activity) is kept.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Tasks currently assigned to this user.
    assigned_tasks: Mapped[list["Task"]] = relationship(
        back_populates="assignee", foreign_keys="Task.assignee_id"
    )

    @property
    def is_admin(self) -> bool:
        """True if this user has the admin role."""
        return self.role == UserRole.ADMIN

    def __repr__(self) -> str:
        """Short text shown when printing a user while debugging."""
        return f"<User id={self.id} email={self.email} role={self.role.value}>"
