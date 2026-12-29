"""Request and response shapes for issues."""

from datetime import datetime

from pydantic import Field, field_validator

from app.models.issue import IssueSeverity, IssueStatus
from app.schemas.common import ApiModel
from app.schemas.user import UserBrief


class IssueCreate(ApiModel):
    """Raise an issue. Only `title` is required."""

    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    severity: IssueSeverity = IssueSeverity.MEDIUM
    task_id: int | None = None  # the task it is about, in the same project
    assignee_id: int | None = None  # who should fix it (a member of the project)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Title must be at least 3 characters")
        return value


class IssueUpdate(ApiModel):
    """Edit an issue. Only the fields sent are changed; send null to clear task or assignee."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    severity: IssueSeverity | None = None
    task_id: int | None = None
    assignee_id: int | None = None


class IssueStatusChange(ApiModel):
    """Move an issue along its lifecycle, with an optional note (added as a comment)."""

    status: IssueStatus
    note: str | None = Field(default=None, max_length=2000)


class IssueOut(ApiModel):
    """An issue as shown in lists and in its detail view."""

    id: int
    project_id: int
    project_name: str
    project_is_archived: bool = False
    task_id: int | None
    task_title: str | None
    title: str
    description: str | None
    severity: IssueSeverity
    status: IssueStatus
    is_open: bool
    reporter: UserBrief | None
    assignee: UserBrief | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    allowed_next: list[IssueStatus] = []  # statuses this user may move it to now


class IssueCommentCreate(ApiModel):
    body: str = Field(min_length=1, max_length=5000)


class IssueCommentOut(ApiModel):
    id: int
    author_id: int | None
    author_name: str | None
    body: str
    created_at: datetime


class IssueEventOut(ApiModel):
    id: int
    action: str
    message: str
    created_at: datetime


class IssueCounts(ApiModel):
    """How many issues are in each status (for the filter chips)."""

    open: int = 0
    in_progress: int = 0
    resolved: int = 0
    closed: int = 0
