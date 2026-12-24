"""Shapes for the team leaderboard."""

from enum import StrEnum

from app.schemas.common import ApiModel


class LeaderboardPeriod(StrEnum):
    """Which completed tasks count towards the score."""

    WEEK = "week"  # last 7 days
    MONTH = "month"  # last 30 days
    ALL = "all"  # all time


class LeaderboardEntry(ApiModel):
    """One person's row on the leaderboard."""

    rank: int
    user_id: int
    full_name: str
    job_title: str | None
    points: int
    completed: int  # tasks completed in the period
    on_time: int  # of those, finished on or before their due date
    on_time_rate: int  # on_time as a share of tasks that had a due date, 0-100
    high_priority_completed: int
    badges: list[str]  # e.g. ["top_performer", "always_on_time"]


class LeaderboardOut(ApiModel):
    """The whole leaderboard for one period, plus the scoring rules shown in the UI."""

    period: LeaderboardPeriod
    points_per_priority: dict[str, int]
    on_time_bonus: int
    entries: list[LeaderboardEntry]
