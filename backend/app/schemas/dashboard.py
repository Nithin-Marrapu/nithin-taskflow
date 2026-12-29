"""Shape of the dashboard summary."""

from app.schemas.common import ApiModel


class EmployeeWorkload(ApiModel):
    """How many tasks one employee has, split by status."""

    user_id: int | None  # None = the "Unassigned" bucket
    full_name: str
    total: int
    todo: int
    in_progress: int
    review: int = 0
    completed: int


class DashboardOut(ApiModel):
    """Everything the dashboard page shows, in one response."""

    total_projects: int
    total_tasks: int
    todo_tasks: int
    in_progress_tasks: int
    review_tasks: int = 0
    completed_tasks: int
    pending_tasks: int  # not completed yet = todo + in progress + review
    overdue_tasks: int
    completion_rate: int  # completed as a share of all tasks, 0-100
    tasks_by_employee: list[EmployeeWorkload]
