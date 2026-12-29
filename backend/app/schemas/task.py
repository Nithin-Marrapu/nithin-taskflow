"""Request and response shapes for tasks, plus the list filters."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from pydantic import Field, field_validator

from app.models.base import TaskPriority, TaskStatus
from app.schemas.common import ApiModel
from app.schemas.user import UserBrief


class TaskCreate(ApiModel):
    """What an admin sends to create a task. Only `title` is required."""

    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    assignee_id: int | None = Field(default=None, description="Employee to assign. Leave empty for unassigned.")
    due_date: date | None = None

    @field_validator("due_date")
    @classmethod
    def due_date_not_in_past(cls, value: date | None) -> date | None:
        """A new task can't be due in the past. (Existing tasks may still become overdue.)"""
        if value is not None and value < date.today():
            raise ValueError("Due date cannot be in the past")
        return value


class TaskUpdate(ApiModel):
    """Admin edit: every field is optional, only the ones sent are changed."""

    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    assignee_id: int | None = None
    due_date: date | None = None


class TaskOut(ApiModel):
    """A task as returned by the API, with the assignee and project name included."""

    id: int
    project_id: int
    project_name: str
    project_is_archived: bool = False  # read-only while the project is archived
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    assignee: UserBrief | None
    due_date: date | None
    is_overdue: bool
    completed_at: datetime | None
    position: int = 0
    created_at: datetime
    updated_at: datetime


class TaskMove(ApiModel):
    """
    A card dropped on the Kanban board.

    `before_task_id` is the card it was dropped above (in the target column),
    or null to drop it at the bottom. Using a neighbour instead of an index
    keeps the order right even when the board is filtered.
    """

    status: TaskStatus
    before_task_id: int | None = None


class BoardColumn(ApiModel):
    """One Kanban column and its cards, top to bottom."""

    status: TaskStatus
    label: str
    tasks: list[TaskOut]


class BoardOut(ApiModel):
    """The whole board: the four columns in order (To Do → In Progress → Review → Completed)."""

    project_id: int | None
    columns: list[BoardColumn]


class ActivityOut(ApiModel):
    """One line of a task's history."""

    id: int
    action: str
    message: str
    actor_name: str | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Filters for listing tasks
# ---------------------------------------------------------------------------
class TaskSortField(StrEnum):
    """Fields tasks can be sorted by."""

    CREATED_AT = "created_at"
    PRIORITY = "priority"
    DUE_DATE = "due_date"


class SortOrder(StrEnum):
    """Sort direction: ascending (A→Z, oldest first) or descending."""

    ASC = "asc"
    DESC = "desc"


@dataclass
class TaskFilters:
    """
    Everything a user can filter, search and sort tasks by.
    Bundled in one object so the service method doesn't need ten parameters.
    """

    project_id: int | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    assignee_id: int | None = None
    search: str | None = None
    overdue_only: bool = False
    due_from: date | None = None  # only tasks due on or after this day
    due_to: date | None = None  # only tasks due on or before this day
    sort_by: TaskSortField = TaskSortField.CREATED_AT
    order: SortOrder = SortOrder.DESC
    limit: int = 50
    offset: int = 0
