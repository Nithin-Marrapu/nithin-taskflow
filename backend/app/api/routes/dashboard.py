"""Dashboard, weekly trend chart, leaderboard (+ CSV) and health-check endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import text

from app.api.deps import CurrentUser, DbSession
from app.api.routes.tasks import csv_response
from app.schemas.charts import WeeklyTrendPoint
from app.schemas.dashboard import DashboardOut
from app.schemas.leaderboard import LeaderboardOut, LeaderboardPeriod
from app.services import ChartService, DashboardService, LeaderboardService
from app.services.export_service import leaderboard_to_csv

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbSession, user: CurrentUser, project_id: int | None = None):
    """
    Company-wide numbers for admins; personal numbers for employees.
    Pass project_id to see the numbers for one project only.
    """
    return DashboardService(db).summary(viewer=user, project_id=project_id)


@router.get("/dashboard/trends", response_model=list[WeeklyTrendPoint])
def weekly_trend(
    db: DbSession,
    user: CurrentUser,
    weeks: Annotated[int, Query(ge=2, le=26, description="How many weeks back")] = 8,
    project_id: int | None = None,
):
    """Tasks created vs. completed per week, for the dashboard chart."""
    return ChartService(db).weekly_trend(user, weeks=weeks, project_id=project_id)


@router.get("/leaderboard/export.csv", response_class=Response)
def export_leaderboard_csv(
    db: DbSession,
    _user: CurrentUser,
    period: LeaderboardPeriod = LeaderboardPeriod.MONTH,
    project_id: int | None = None,
    job_title: Annotated[str | None, Query(max_length=100)] = None,
):
    """Download the leaderboard (same filters as the page) as a CSV file."""
    board = LeaderboardService(db).build(period, project_id=project_id, job_title=job_title or None)
    return csv_response(leaderboard_to_csv(board), f"leaderboard-{period.value}.csv")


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
