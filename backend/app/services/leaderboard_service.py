"""
Team leaderboard: ranks employees by the work they have completed.

Scoring (simple, so everyone understands it):
    High priority task completed    → 3 points
    Medium priority task completed  → 2 points
    Low priority task completed     → 1 point
    Finished on or before due date  → +1 bonus point

Filters (optional, can be combined):
    project_id  → only tasks from that project count
    job_title   → only people with that job title are ranked (e.g. "Backend Developer")

Badges:
    top_performer       → rank 1 (with at least one point)
    always_on_time      → every task with a due date finished on time (at least 2 such tasks)
    high_priority_hero  → completed 2 or more high-priority tasks
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.models import Project, Task, TaskPriority, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.leaderboard import LeaderboardEntry, LeaderboardOut, LeaderboardPeriod
from app.services.base import BaseService

POINTS_PER_PRIORITY = {TaskPriority.HIGH: 3, TaskPriority.MEDIUM: 2, TaskPriority.LOW: 1}
ON_TIME_BONUS = 1
PERIOD_DAYS = {LeaderboardPeriod.WEEK: 7, LeaderboardPeriod.MONTH: 30, LeaderboardPeriod.ALL: None}


@dataclass
class _Score:
    """Running totals for one employee while the leaderboard is being built."""

    points: int = 0
    completed: int = 0
    with_due_date: int = 0
    on_time: int = 0
    high_priority: int = 0
    badges: list[str] = field(default_factory=list)


class LeaderboardService(BaseService):
    """Builds the ranked leaderboard for a chosen period."""

    def build(
        self, period: LeaderboardPeriod, project_id: int | None = None, job_title: str | None = None
    ) -> LeaderboardOut:
        """Score every active employee for the period (and optional filters) and return them ranked."""
        if project_id is not None:
            self._get_or_404(Project, project_id, "Project")  # clear 404 instead of an empty board

        team = self._active_employees()
        employees = [e for e in team if job_title is None or (e.job_title or "").lower() == job_title.lower()]
        scores = {employee.id: _Score() for employee in employees}

        for task in self._completed_tasks(period, project_id):
            if task.assignee_id in scores:
                self._add_task(scores[task.assignee_id], task)

        ranked = sorted(employees, key=lambda e: (-scores[e.id].points, -scores[e.id].completed, e.full_name))
        entries = self._to_entries(ranked, scores)

        return LeaderboardOut(
            period=period,
            project_id=project_id,
            job_title=job_title,
            job_titles=sorted({e.job_title for e in team if e.job_title}),
            points_per_priority={priority.value: points for priority, points in POINTS_PER_PRIORITY.items()},
            on_time_bonus=ON_TIME_BONUS,
            entries=entries,
        )

    # -------------------------------- Helpers ---------------------------------
    def _active_employees(self) -> list[User]:
        """Every active employee, sorted by name (admins are not ranked)."""
        query = select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True)).order_by(User.full_name)
        return list(self.db.scalars(query))

    def _completed_tasks(self, period: LeaderboardPeriod, project_id: int | None = None) -> list[Task]:
        """Tasks completed within the period, optionally only from one project."""
        query = select(Task).where(Task.status == TaskStatus.COMPLETED, Task.assignee_id.is_not(None))
        if project_id is not None:
            query = query.where(Task.project_id == project_id)
        days = PERIOD_DAYS[period]
        if days is not None:
            query = query.where(Task.completed_at >= utcnow() - timedelta(days=days))
        return list(self.db.scalars(query))

    @staticmethod
    def _add_task(score: _Score, task: Task) -> None:
        """Add one completed task's points to an employee's score."""
        score.completed += 1
        score.points += POINTS_PER_PRIORITY[task.priority]
        if task.priority == TaskPriority.HIGH:
            score.high_priority += 1
        if task.due_date is not None:
            score.with_due_date += 1
            if LeaderboardService._finished_on_time(task.completed_at, task.due_date):
                score.on_time += 1
                score.points += ON_TIME_BONUS

    @staticmethod
    def _finished_on_time(completed_at: datetime | None, due_date: date) -> bool:
        """True if the task was completed on or before its due date."""
        return completed_at is not None and completed_at.date() <= due_date

    @staticmethod
    def _to_entries(ranked: list[User], scores: dict[int, _Score]) -> list[LeaderboardEntry]:
        """
        Turn scores into leaderboard rows with ranks and badges.
        People with the same points and completed count share a rank (1, 2, 2, 4...).
        """
        entries: list[LeaderboardEntry] = []
        for position, employee in enumerate(ranked, start=1):
            score = scores[employee.id]
            previous = entries[-1] if entries else None
            same_as_previous = previous and (previous.points, previous.completed) == (score.points, score.completed)
            rank = previous.rank if same_as_previous else position

            badges = []
            if rank == 1 and score.points > 0:
                badges.append("top_performer")
            if score.with_due_date >= 2 and score.on_time == score.with_due_date:
                badges.append("always_on_time")
            if score.high_priority >= 2:
                badges.append("high_priority_hero")

            entries.append(
                LeaderboardEntry(
                    rank=rank,
                    user_id=employee.id,
                    full_name=employee.full_name,
                    job_title=employee.job_title,
                    points=score.points,
                    completed=score.completed,
                    on_time=score.on_time,
                    on_time_rate=round(score.on_time * 100 / score.with_due_date) if score.with_due_date else 0,
                    high_priority_completed=score.high_priority,
                    badges=badges,
                )
            )
        return entries
