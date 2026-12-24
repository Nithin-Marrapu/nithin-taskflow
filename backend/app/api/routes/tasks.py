"""Task endpoints: list with filters, view, update (incl. status), delete, history."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models import TaskPriority, TaskStatus
from app.schemas.common import Page
from app.schemas.task import ActivityOut, SortOrder, TaskFilters, TaskOut, TaskSortField, TaskUpdate
from app.services import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def task_filters(
    project_id: int | None = None,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    assignee_id: Annotated[int | None, Query(description="Employee id. Use 0 for unassigned tasks.")] = None,
    search: Annotated[str | None, Query(max_length=100, description="Matches task title or description")] = None,
    overdue_only: bool = False,
    due_from: Annotated[date | None, Query(description="Only tasks due on or after this date")] = None,
    due_to: Annotated[date | None, Query(description="Only tasks due on or before this date")] = None,
    sort_by: TaskSortField = TaskSortField.CREATED_AT,
    order: SortOrder = SortOrder.DESC,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskFilters:
    """Collect the query-string filters into one TaskFilters object (shared by two routes)."""
    return TaskFilters(
        project_id=project_id,
        status=status,
        priority=priority,
        assignee_id=assignee_id,
        search=search,
        overdue_only=overdue_only,
        due_from=due_from,
        due_to=due_to,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )


@router.get("", response_model=Page[TaskOut])
def list_tasks(db: DbSession, user: CurrentUser, filters: Annotated[TaskFilters, Depends(task_filters)]):
    """
    Search, filter and sort tasks.
    Admins search all tasks; employees automatically see only their own ("My Tasks").
    """
    items, total = TaskService(db).list_tasks(filters, viewer=user)
    return Page(items=items, total=total)


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: DbSession, user: CurrentUser):
    """One task. Employees get 404 for tasks that aren't theirs."""
    return TaskService(db).get(task_id, viewer=user)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, data: TaskUpdate, db: DbSession, user: CurrentUser):
    """
    Update a task. Admins can change anything.
    Employees can only send `{"status": "..."}` for their own tasks.
    """
    return TaskService(db).update(task_id, data, actor=user)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: DbSession, admin: AdminUser) -> None:
    """Delete a task and its history (admin only)."""
    TaskService(db).delete(task_id, actor=admin)


@router.get("/{task_id}/activity", response_model=list[ActivityOut])
def task_activity(task_id: int, db: DbSession, user: CurrentUser):
    """Who changed what on this task, newest first."""
    return TaskService(db).list_activity(task_id, viewer=user)
