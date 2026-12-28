"""Schemas for the chart endpoints."""

from datetime import date

from app.schemas.common import ApiModel


class WeeklyTrendPoint(ApiModel):
    """How many tasks were created and completed in one week (Monday to Sunday)."""

    week_start: date
    created: int
    completed: int


class BurndownPoint(ApiModel):
    """One day of a project's burndown chart."""

    day: date
    remaining: int  # open tasks at the end of that day
    completed: int  # tasks completed so far (cumulative)
    ideal: float | None  # where "remaining" should be to finish by the deadline (None without a deadline)


class BurndownOut(ApiModel):
    """The burndown chart for one project."""

    project_id: int
    deadline: date | None
    points: list[BurndownPoint]
