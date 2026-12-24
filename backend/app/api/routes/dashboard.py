"""Dashboard and health-check endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardOut
from app.services import DashboardService

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbSession, user: CurrentUser):
    """Company-wide numbers for admins; personal numbers for employees."""
    return DashboardService(db).summary(viewer=user)


@router.get("/health", tags=["Health"])
def health(db: DbSession) -> dict[str, str]:
    """Used by Docker and monitoring to check the API and database are up."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
