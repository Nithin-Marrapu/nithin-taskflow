"""Dashboard, leaderboard and health-check endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardOut
from app.schemas.leaderboard import LeaderboardOut, LeaderboardPeriod
from app.services import DashboardService, LeaderboardService

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbSession, user: CurrentUser, project_id: int | None = None):
    """
    Company-wide numbers for admins; personal numbers for employees.
    Pass project_id to see the numbers for one project only.
    """
    return DashboardService(db).summary(viewer=user, project_id=project_id)


@router.get("/leaderboard", response_model=LeaderboardOut)
def leaderboard(
    db: DbSession,
    _user: CurrentUser,
    period: LeaderboardPeriod = LeaderboardPeriod.MONTH,
    project_id: Annotated[int | None, Query(description="Only count tasks from this project")] = None,
    job_title: Annotated[str | None, Query(max_length=100, description="Only rank people with this job title")] = None,
):
    """
    Team leaderboard: employees ranked by points for completed tasks.
    Everyone can see it, so the whole team can follow who's leading.
    Optional filters: one project, and/or one job title.
    """
    return LeaderboardService(db).build(period, project_id=project_id, job_title=job_title or None)


@router.get("/health", tags=["Health"])
def health(db: DbSession) -> dict[str, str]:
    """Used by Docker and monitoring to check the API and database are up."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
