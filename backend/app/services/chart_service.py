"""
Data for the charts: tasks created/completed per week, and project burndown.

The numbers are worked out in Python from each task's created_at and
completed_at. Grouping by week in SQL is different on PostgreSQL, MySQL and
SQLite (date_trunc vs. YEARWEEK vs. strftime), so doing it here keeps one
version of the code working on all three. Only two date columns per task are
loaded, so this stays fast for thousands of tasks.

Like the dashboard: admins see everything, employees see only their own tasks.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.core.exceptions import NotFoundError
from app.models import Task, User
from app.schemas.charts import BurndownOut, BurndownPoint, WeeklyTrendPoint
from app.services.base import BaseService
from app.services.project_service import ProjectService


class ChartService(BaseService):
    """Build chart data for the dashboard and project pages."""

    def weekly_trend(
        self, viewer: User, weeks: int = 8, project_id: int | None = None, today: date | None = None
    ) -> list[WeeklyTrendPoint]:
        """Tasks created and completed in each of the last `weeks` weeks, oldest first."""
        today = today or date.today()
        this_monday = today - timedelta(days=today.weekday())
        week_starts = [this_monday - timedelta(weeks=n) for n in range(weeks - 1, -1, -1)]

        created_days, completed_days = self._task_dates(viewer, project_id)
        return [
            WeeklyTrendPoint(
                week_start=start,
                created=_count_between(created_days, start, start + timedelta(days=6)),
                completed=_count_between(completed_days, start, start + timedelta(days=6)),
            )
            for start in week_starts
        ]

    def burndown(self, project_id: int, viewer: User, days: int = 30, today: date | None = None) -> BurndownOut:
        """
        Open tasks left at the end of each of the last `days` days.

        remaining(day) = tasks created on or before that day, minus those completed by then.
        The "ideal" line goes straight from the first day's remaining count down
        to zero on the project's deadline: above it = behind schedule.
        """
        today = today or date.today()
        projects = ProjectService(self.db)
        project = projects.get(project_id)
        if not projects.can_view(project_id, viewer):
            raise NotFoundError(f"Project {project_id} not found")

        rows = self._date_rows(viewer, project_id)
        first_day = today - timedelta(days=days - 1)
        points = []
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            created = sum(1 for created_on, _ in rows if created_on <= day)
            completed = sum(1 for _, completed_on in rows if completed_on and completed_on <= day)
            points.append(BurndownPoint(day=day, remaining=created - completed, completed=completed, ideal=None))

        _add_ideal_line(points, project.deadline)
        return BurndownOut(project_id=project.id, deadline=project.deadline, points=points)

    # -------------------------------- Helpers ---------------------------------
    def _date_rows(self, viewer: User, project_id: int | None) -> list[tuple[date, date | None]]:
        """(created day, completed day or None) for every task the viewer may see."""
        query = select(Task.created_at, Task.completed_at)
        if not viewer.is_admin:
            query = query.where(Task.assignee_id == viewer.id)
        if project_id is not None:
            query = query.where(Task.project_id == project_id)
        return [
            (_day(created), _day(completed) if completed else None) for created, completed in self.db.execute(query)
        ]

    def _task_dates(self, viewer: User, project_id: int | None) -> tuple[list[date], list[date]]:
        """Two lists: the days tasks were created, and the days tasks were completed."""
        rows = self._date_rows(viewer, project_id)
        return [created for created, _ in rows], [completed for _, completed in rows if completed]


def _add_ideal_line(points: list[BurndownPoint], deadline: date | None) -> None:
    """Fill in `ideal`: a straight line from the first day's remaining count to 0 on the deadline."""
    if not points or deadline is None or deadline <= points[0].day:
        return
    start, total_days = points[0].remaining, (deadline - points[0].day).days
    for point in points:
        days_in = (point.day - points[0].day).days
        point.ideal = round(max(start * (1 - days_in / total_days), 0), 1)


def _count_between(days: list[date], first: date, last: date) -> int:
    """How many of the days fall between first and last (both included)."""
    return sum(1 for day in days if first <= day <= last)


def _day(moment: datetime) -> date:
    """The calendar day of a timestamp."""
    return moment.date()
