"""Common parent for all service classes."""

from typing import TypeVar

from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.exceptions import NotFoundError

ModelT = TypeVar("ModelT", bound=Base)


class BaseService:
    """
    A service holds the business logic for one area (users, projects, tasks...).

    Routes stay thin: they read the request, call a service method and return
    the result. Keeping logic here makes it reusable and easy to unit test.
    """

    def __init__(self, db: Session) -> None:
        """Keep the database session for this request."""
        self.db = db

    def _get_or_404(self, model: type[ModelT], record_id: int, label: str) -> ModelT:
        """Fetch one record by id, or raise NotFoundError with a clear message."""
        record = self.db.get(model, record_id)
        if record is None:
            raise NotFoundError(f"{label} {record_id} not found")
        return record
