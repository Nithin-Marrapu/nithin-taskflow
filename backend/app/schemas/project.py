"""Request and response shapes for projects."""

from datetime import date, datetime

from pydantic import Field

from app.models.base import ProjectStatus
from app.schemas.common import ApiModel
from app.schemas.user import UserBrief


class ProjectCreate(ApiModel):
    """What an admin sends to create a project. Only `name` is required."""

    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus = ProjectStatus.ACTIVE
    deadline: date | None = None


class ProjectUpdate(ApiModel):
    """Every field is optional: only the ones sent are changed."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    deadline: date | None = None


class MemberAdd(ApiModel):
    """Add one person to a project."""

    user_id: int


class ProjectMemberOut(ApiModel):
    """A person who can see the project, and why."""

    user: UserBrief
    job_title: str | None = None
    added_at: datetime | None = None  # empty for people who are members through a task
    added_by: UserBrief | None = None
    via_task: bool = False  # True = member because they have a task here (can't be removed)


class ProjectOut(ApiModel):
    """A project plus live task counts, so the list can show progress bars."""

    id: int
    name: str
    description: str | None
    status: ProjectStatus
    deadline: date | None
    created_at: datetime
    updated_at: datetime
    is_archived: bool = False
    archived_at: datetime | None = None
    archived_by: UserBrief | None = None  # who put it in the archive
    member_count: int = 0  # people who can see the project (added + with a task)

    task_count: int = 0
    completed_count: int = 0
    in_progress_count: int = 0
    review_count: int = 0
    todo_count: int = 0
    progress_percent: int = 0  # completed tasks as a share of all tasks, 0-100
