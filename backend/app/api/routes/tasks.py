"""Task endpoints: list with filters, CSV export, view, update (incl. status), delete, history, comments."""

from dataclasses import replace
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models import TaskPriority, TaskStatus
from app.schemas.collaboration import CommentCreate, CommentOut
from app.schemas.common import Page
from app.schemas.task import (
    ActivityOut,
    BoardOut,
    SortOrder,
    TaskFilters,
    TaskMove,
    TaskOut,
    TaskSortField,
    TaskUpdate,
)
from app.services import CommentService, TaskService
from app.services.export_service import tasks_to_csv

# Most rows one CSV export may contain (keeps a huge export from slowing the server).
EXPORT_LIMIT = 5000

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


# Declared before "/{task_id}", otherwise FastAPI would read "export.csv" as a task id.
@router.get("/export.csv", response_class=Response)
def export_tasks_csv(db: DbSession, user: CurrentUser, filters: Annotated[TaskFilters, Depends(task_filters)]):
    """
    Download the tasks matching the current filters as a CSV file (opens in Excel).
    Employees only get their own tasks, exactly like the list.
    """
    all_matching = replace(filters, limit=EXPORT_LIMIT, offset=0)
    tasks, _total = TaskService(db).list_tasks(all_matching, viewer=user)
    return csv_response(tasks_to_csv(tasks), "tasks.csv")


@router.get("/board", response_model=BoardOut)
def kanban_board(
    db: DbSession,
    user: CurrentUser,
    project_id: int | None = None,
    assignee_id: Annotated[int | None, Query(description="Employee id. Use 0 for unassigned tasks.")] = None,
    priority: TaskPriority | None = None,
):
    """Kanban board: To Do, In Progress, Review and Completed columns, cards in board order."""
    return TaskService(db).board(user, project_id=project_id, assignee_id=assignee_id, priority=priority)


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


@router.patch("/{task_id}/move", response_model=TaskOut)
def move_task(task_id: int, data: TaskMove, db: DbSession, user: CurrentUser):
    """Drag-and-drop: put a card in a column, above `before_task_id` (or at the bottom)."""
    return TaskService(db).move(task_id, data, user)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: DbSession, admin: AdminUser) -> None:
    """Delete a task and its history (admin only)."""
    TaskService(db).delete(task_id, actor=admin)


@router.get("/{task_id}/activity", response_model=list[ActivityOut])
def task_activity(task_id: int, db: DbSession, user: CurrentUser):
    """Who changed what on this task, newest first."""
    return TaskService(db).list_activity(task_id, viewer=user)


@router.get("/{task_id}/comments", response_model=list[CommentOut])
def list_comments(task_id: int, db: DbSession, user: CurrentUser):
    """The discussion on a task, oldest first."""
    return CommentService(db).list_comments(task_id, viewer=user)


@router.post("/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(task_id: int, data: CommentCreate, db: DbSession, user: CurrentUser):
    """
    Comment on a task. Mention people with @firstname (e.g. "@Ravi can you check?").
    Mentioned people, the assignee and the task's creator are notified.
    """
    return CommentService(db).add(task_id, data.body, author=user)


def csv_response(content: str, filename: str) -> Response:
    """Send text as a downloadable CSV file. The BOM (\ufeff) makes Excel read accents correctly."""
    return Response(
        content="\ufeff" + content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
