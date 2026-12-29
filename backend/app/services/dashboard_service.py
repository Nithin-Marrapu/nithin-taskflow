"""Business logic for the dashboard: totals, status breakdown and workload per employee."""

from datetime import date

from sqlalchemy import func, select

from app.core.exceptions import NotFoundError
from app.models import Project, Task, TaskStatus, User, UserRole
from app.schemas.dashboard import DashboardOut, EmployeeWorkload
from app.services.base import BaseService
from app.services.project_service import ProjectService


class DashboardService(BaseService):
    """Builds the numbers shown on the dashboard."""

    def summary(self, viewer: User, project_id: int | None = None) -> DashboardOut:
        """
        Build the dashboard numbers with a few grouped queries.

        Admins see the whole company. Employees see the same numbers, but only
        for their own tasks and the projects those tasks belong to.
        With project_id, every number is limited to that one project.
        """
        scope = [] if viewer.is_admin else [Task.assignee_id == viewer.id]
        if project_id is not None:
            self._ensure_project_visible(project_id, viewer)
            scope.append(Task.project_id == project_id)
        else:
            # The dashboard is about current work: archived projects are left out.
            scope.append(Task.project_id.in_(select(Project.id).where(Project.archived_at.is_(None))))

        # 1. Tasks per status, e.g. {todo: 4, in_progress: 2, completed: 7}
        status_counts = dict(
            self.db.execute(select(Task.status, func.count(Task.id)).where(*scope).group_by(Task.status)).all()
        )
        todo = status_counts.get(TaskStatus.TODO, 0)
        in_progress = status_counts.get(TaskStatus.IN_PROGRESS, 0)
        review = status_counts.get(TaskStatus.REVIEW, 0)
        completed = status_counts.get(TaskStatus.COMPLETED, 0)
        total_tasks = todo + in_progress + review + completed

        # 2. Overdue tasks: due date passed and not completed.
        overdue = (
            self.db.scalar(
                select(func.count(Task.id)).where(
                    *scope, Task.due_date < date.today(), Task.status != TaskStatus.COMPLETED
                )
            )
            or 0
        )

        # 3. Projects: all of them for admins, only "their" projects for employees.
        if project_id is not None:
            total_projects = 1  # filtered to one project
        elif viewer.is_admin:
            total_projects = self.db.scalar(select(func.count(Project.id)).where(Project.archived_at.is_(None))) or 0
        else:
            total_projects = self.db.scalar(select(func.count(func.distinct(Task.project_id))).where(*scope)) or 0

        return DashboardOut(
            total_projects=total_projects,
            total_tasks=total_tasks,
            todo_tasks=todo,
            in_progress_tasks=in_progress,
            review_tasks=review,
            completed_tasks=completed,
            pending_tasks=todo + in_progress + review,
            overdue_tasks=overdue,
            completion_rate=round(completed * 100 / total_tasks) if total_tasks else 0,
            tasks_by_employee=self._workload(viewer, project_id),
        )

    def _ensure_project_visible(self, project_id: int, viewer: User) -> None:
        """404 if the project doesn't exist, or if an employee has no tasks in it."""
        self._get_or_404(Project, project_id, "Project")
        if not ProjectService(self.db).can_view(project_id, viewer):
            raise NotFoundError("Project not found")

    def _workload(self, viewer: User, project_id: int | None = None) -> list[EmployeeWorkload]:
        """
        Tasks per employee, split by status (optionally only in one project).

        Every active employee is listed (even with zero tasks, so admins can see
        who is free), plus an "Unassigned" row if any tasks have no owner.
        """
        query = select(Task.assignee_id, Task.status, func.count(Task.id)).group_by(Task.assignee_id, Task.status)
        if project_id is not None:
            query = query.where(Task.project_id == project_id)
        else:
            query = query.where(Task.project_id.in_(select(Project.id).where(Project.archived_at.is_(None))))
        rows = self.db.execute(query).all()

        # counts[user_id][status] = number of tasks
        counts: dict[int | None, dict[TaskStatus, int]] = {}
        for assignee_id, status, count in rows:
            counts.setdefault(assignee_id, {})[status] = count

        employees_query = select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True))
        if not viewer.is_admin:
            employees_query = employees_query.where(User.id == viewer.id)
        employees = list(self.db.scalars(employees_query.order_by(User.full_name)))

        workload = [self._row(user.id, user.full_name, counts.get(user.id, {})) for user in employees]
        if viewer.is_admin and None in counts:
            workload.append(self._row(None, "Unassigned", counts[None]))

        # Busiest people first.
        return sorted(workload, key=lambda row: row.total, reverse=True)

    @staticmethod
    def _row(user_id: int | None, name: str, by_status: dict[TaskStatus, int]) -> EmployeeWorkload:
        """Turn one person's status counts into an EmployeeWorkload row."""
        todo = by_status.get(TaskStatus.TODO, 0)
        in_progress = by_status.get(TaskStatus.IN_PROGRESS, 0)
        review = by_status.get(TaskStatus.REVIEW, 0)
        completed = by_status.get(TaskStatus.COMPLETED, 0)
        return EmployeeWorkload(
            user_id=user_id,
            full_name=name,
            total=todo + in_progress + review + completed,
            todo=todo,
            in_progress=in_progress,
            review=review,
            completed=completed,
        )
