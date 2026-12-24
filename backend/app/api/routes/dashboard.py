"""Dashboard, leaderboard and health-check endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardOut
from app.schemas.leaderboard import LeaderboardOut, LeaderboardPeriod
from app.services import DashboardService, LeaderboardService

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbSession, user: CurrentUser):
    """Company-wide numbers for admins; personal numbers for employees."""
    return DashboardService(db).summary(viewer=user)


@router.get("/leaderboard", response_model=LeaderboardOut)
def leaderboard(db: DbSession, _user: CurrentUser, period: LeaderboardPeriod = LeaderboardPeriod.MONTH):
    """
    Team leaderboard: employees ranked by points for completed tasks.
    Everyone can see it, so the whole team can follow who's leading.
    """
    return LeaderboardService(db).build(period)


@router.get("/health", tags=["Health"])
def health(db: DbSession) -> dict[str, str]:
    """Used by Docker and monitoring to check the API and database are up."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
