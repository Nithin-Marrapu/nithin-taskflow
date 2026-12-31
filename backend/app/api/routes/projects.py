"""Project endpoints, plus creating and listing the tasks inside a project."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.api.routes.tasks import task_filters
from app.core.exceptions import NotFoundError
from app.models import ProjectStatus
from app.schemas.charts import BurndownOut
from app.schemas.common import Page
from app.schemas.project import MemberAdd, ProjectCreate, ProjectMemberOut, ProjectOut, ProjectUpdate
from app.schemas.task import TaskCreate, TaskFilters, TaskOut
from app.services import ChartService, ProjectService, TaskService

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(
    db: DbSession,
    user: CurrentUser,
    search: str | None = None,
    status: ProjectStatus | None = None,
    archived: Annotated[bool, Query(description="true = the archived-projects list instead of active ones")] = False,
):
    """All projects for admins; for employees, only projects that contain their tasks."""
    return ProjectService(db).list_projects(viewer=user, search=search, status=status, archived=archived)


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(data: ProjectCreate, db: DbSession, admin: AdminUser):
    """Create a project and return it with its (empty) task counts."""
    service = ProjectService(db)
    project = service.create(data, actor=admin)
    return service.get_with_stats(project.id, viewer=admin)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: DbSession, user: CurrentUser):
    """Project details with task counts and progress."""
    service = ProjectService(db)
    if not service.can_view(project_id, user):
        raise NotFoundError(f"Project {project_id} not found")
    return service.get_with_stats(project_id, viewer=user)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, data: ProjectUpdate, db: DbSession, admin: AdminUser):
    """Change a project's details and return it with fresh task counts."""
    service = ProjectService(db)
    service.update(project_id, data, actor=admin)
    return service.get_with_stats(project_id, viewer=admin)


@router.get("/{project_id}/members", response_model=list[ProjectMemberOut])
def list_members(project_id: int, db: DbSession, user: CurrentUser):
    """People who can see the project: added members and employees with a task in it."""
    return ProjectService(db).members(project_id, viewer=user)


@router.post("/{project_id}/members", response_model=list[ProjectMemberOut], status_code=status.HTTP_201_CREATED)
def add_member(project_id: int, data: MemberAdd, db: DbSession, admin: AdminUser):
    """Add an employee to the project; they can then see its files and issues and add files."""
    return ProjectService(db).add_member(project_id, data.user_id, actor=admin)


@router.delete("/{project_id}/members/{user_id}", response_model=list[ProjectMemberOut])
def remove_member(project_id: int, user_id: int, db: DbSession, admin: AdminUser):
    """Remove someone who was added (people with tasks here stay members through their tasks)."""
    return ProjectService(db).remove_member(project_id, user_id, actor=admin)


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: int, db: DbSession, admin: AdminUser):
    """Archive a project: kept with all its tasks, hidden from active lists, read-only."""
    service = ProjectService(db)
    service.archive(project_id, actor=admin)
    return service.get_with_stats(project_id, viewer=admin)


@router.post("/{project_id}/restore", response_model=ProjectOut)
def restore_project(project_id: int, db: DbSession, admin: AdminUser):
    """Bring an archived project back: active and editable again."""
    service = ProjectService(db)
    service.restore(project_id, actor=admin)
    return service.get_with_stats(project_id, viewer=admin)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: DbSession, admin: AdminUser) -> None:
    """Delete a project and all of its tasks."""
    ProjectService(db).delete(project_id, actor=admin)


# ----------------------------- Tasks inside a project -----------------------------
@router.get("/{project_id}/tasks", response_model=Page[TaskOut])
def list_project_tasks(
    project_id: int, db: DbSession, user: CurrentUser, filters: Annotated[TaskFilters, Depends(task_filters)]
):
    """Tasks of one project, with the same filters, search and sorting as `GET /tasks`."""
    if not ProjectService(db).can_view(project_id, user):
        raise NotFoundError(f"Project {project_id} not found")
    filters.project_id = project_id
    items, total = TaskService(db).list_tasks(filters, viewer=user)
    return Page(items=items, total=total)


@router.post("/{project_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(project_id: int, data: TaskCreate, db: DbSession, admin: AdminUser):
    """Create a task in this project and optionally assign it to an employee."""
    return TaskService(db).create(project_id, data, actor=admin)


@router.get("/{project_id}/burndown", response_model=BurndownOut)
def project_burndown(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    days: Annotated[int, Query(ge=7, le=90, description="How many days back")] = 30,
):
    """Open tasks left per day (burndown chart), with an ideal line to the deadline."""
    return ChartService(db).burndown(project_id, user, days=days)
