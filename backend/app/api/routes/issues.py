"""
Issue tracking endpoints.

    GET  /api/issues                          issues you can see (all projects), with filters
    GET  /api/projects/{id}/issues            one project's issues
    POST /api/projects/{id}/issues            raise an issue
    GET  /api/issues/{id}                     one issue
    PATCH /api/issues/{id}                    edit details / assign
    POST /api/issues/{id}/status              move along the lifecycle (incl. reopen)
    GET/POST /api/issues/{id}/comments        discussion
    GET  /api/issues/{id}/history             what happened, newest first
    DELETE /api/issues/{id}                   admins only
"""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models import IssueSeverity, IssueStatus
from app.schemas.common import ApiModel
from app.schemas.issue import (
    IssueCommentCreate,
    IssueCommentOut,
    IssueCounts,
    IssueCreate,
    IssueEventOut,
    IssueOut,
    IssueStatusChange,
    IssueUpdate,
)
from app.services.issue_service import IssueService

router = APIRouter(tags=["Issues"])


class IssueList(ApiModel):
    """A list of issues plus how many are in each status."""

    items: list[IssueOut]
    total: int
    counts: IssueCounts


def _list(db, user, **filters) -> IssueList:
    service = IssueService(db)
    issues, counts = service.list_issues(user, **filters)
    return IssueList(items=[service.to_out(i, user) for i in issues], total=len(issues), counts=counts)


@router.get("/issues", response_model=IssueList)
def list_all_issues(
    db: DbSession,
    user: CurrentUser,
    status: IssueStatus | None = None,
    severity: IssueSeverity | None = None,
    assignee_id: Annotated[int | None, Query(description="User id; 0 = unassigned")] = None,
    search: str | None = None,
    open_only: Annotated[bool, Query(description="true = only open and in-progress issues")] = False,
    project_id: int | None = None,
):
    """Issues you can see across projects (archived projects are left out unless project_id is set)."""
    return _list(
        db,
        user,
        project_id=project_id,
        status=status,
        severity=severity,
        assignee_id=assignee_id,
        search=search,
        open_only=open_only,
    )


@router.get("/projects/{project_id}/issues", response_model=IssueList)
def list_project_issues(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    status: IssueStatus | None = None,
    severity: IssueSeverity | None = None,
    assignee_id: int | None = None,
    search: str | None = None,
):
    """One project's issues, most urgent first."""
    return _list(
        db, user, project_id=project_id, status=status, severity=severity, assignee_id=assignee_id, search=search
    )


@router.post("/projects/{project_id}/issues", response_model=IssueOut, status_code=status.HTTP_201_CREATED)
def raise_issue(project_id: int, data: IssueCreate, db: DbSession, user: CurrentUser):
    """Raise an issue in a project you're a member of."""
    service = IssueService(db)
    return service.to_out(service.create(project_id, data, user), user)


@router.get("/issues/{issue_id}", response_model=IssueOut)
def get_issue(issue_id: int, db: DbSession, user: CurrentUser):
    service = IssueService(db)
    return service.to_out(service.get(issue_id, user), user)


@router.patch("/issues/{issue_id}", response_model=IssueOut)
def update_issue(issue_id: int, data: IssueUpdate, db: DbSession, user: CurrentUser):
    """Edit details or (re)assign. Admins and the reporter."""
    service = IssueService(db)
    return service.to_out(service.update(issue_id, data, user), user)


@router.post("/issues/{issue_id}/status", response_model=IssueOut)
def change_issue_status(issue_id: int, data: IssueStatusChange, db: DbSession, user: CurrentUser):
    """Move the issue: Open → In progress → Resolved → Closed, or reopen it."""
    service = IssueService(db)
    return service.to_out(service.change_status(issue_id, data, user), user)


@router.get("/issues/{issue_id}/comments", response_model=list[IssueCommentOut])
def list_issue_comments(issue_id: int, db: DbSession, user: CurrentUser):
    return IssueService(db).comments(issue_id, user)


@router.post("/issues/{issue_id}/comments", response_model=IssueCommentOut, status_code=status.HTTP_201_CREATED)
def add_issue_comment(issue_id: int, data: IssueCommentCreate, db: DbSession, user: CurrentUser):
    return IssueService(db).add_comment(issue_id, data.body, user)


@router.get("/issues/{issue_id}/history", response_model=list[IssueEventOut])
def issue_history(issue_id: int, db: DbSession, user: CurrentUser):
    return IssueService(db).history(issue_id, user)


@router.delete("/issues/{issue_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_issue(issue_id: int, db: DbSession, admin: AdminUser) -> None:
    IssueService(db).delete(issue_id, admin)
