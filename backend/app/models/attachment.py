"""
The `attachments` table: files uploaded to a project or to a task.

Only the file's details (name, type, size, who, when) live in the database.
The file itself is kept in file storage (see app/integrations/storage.py) under
`storage_key`, a random name, so a user-chosen file name can never be used to
reach other files on the server.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import utcnow

if TYPE_CHECKING:
    from app.models.user import User


class Attachment(Base):
    """One uploaded file, attached to exactly one project OR one task."""

    __tablename__ = "attachments"
    # A file belongs to a project OR a task, never both and never neither. The service enforces
    # this (it sets exactly one). It isn't a database CHECK constraint because MySQL doesn't allow
    # CHECK constraints on columns that have ON DELETE CASCADE foreign keys.

    id: Mapped[int] = mapped_column(primary_key=True)
    # CASCADE: deleting the project or task deletes these rows (the service removes the files).
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)

    original_name: Mapped[str] = mapped_column(String(255), nullable=False)  # shown to users
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)  # detected from the file's bytes
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # random file name in storage

    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_by: Mapped["User | None"] = relationship()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    @property
    def is_previewable(self) -> bool:
        """Images and PDFs can be shown in the browser; everything else is download-only."""
        return self.content_type.startswith("image/") or self.content_type == "application/pdf"

    def __repr__(self) -> str:
        return f"<Attachment {self.id} {self.original_name!r}>"
