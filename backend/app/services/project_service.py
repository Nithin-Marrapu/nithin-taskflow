"""Business logic for projects: create, list with progress, update and delete."""

from collections import defaultdict

from sqlalchemy import func, select

from app.core.exceptions import ConflictError
from app.models import Project, ProjectStatus, Task, TaskStatus, User
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.audit_service import record_event
from app.services.base import BaseService


class ProjectService(BaseService):
    """Create, list, update and delete projects, and work out their progress."""

    # --------------------------------- Reads ----------------------------------
    def get(self, project_id: int) -> Project:
        """Fetch one project by id, or raise NotFoundError."""
        return self._get_or_404(Project, project_id, "Project")

    def get_with_stats(self, project_id: int, viewer: User) -> ProjectOut:
        """One project plus its task counts (an employee only counts their own tasks)."""
        project = self.get(project_id)
        return self._with_stats([project], viewer)[0]

    def list_projects(
        self, viewer: User, search: str | None = None, status: ProjectStatus | None = None
    ) -> list[ProjectOut]:
        """
        List projects with their progress.

        - Admins see every project.
        - Employees see only projects where they have at least one task.
        """
        query = select(Project).order_by(Project.created_at.desc(), Project.id.desc())
        if not viewer.is_admin:
            query = query.where(Project.id.in_(select(Task.project_id).where(Task.assignee_id == viewer.id)))
        if search:
            query = query.where(Project.name.ilike(f"%{search}%"))
        if status is not None:
            query = query.where(Project.status == status)
        return self._with_stats(list(self.db.scalars(query)), viewer)

    def can_view(self, project_id: int, viewer: User) -> bool:
        """Admins can view any project; employees only ones containing their tasks."""
        if viewer.is_admin:
            return True
        has_task = self.db.scalar(
            select(Task.id).where(Task.project_id == project_id, Task.assignee_id == viewer.id).limit(1)
        )
        return has_task is not None

    # -------------------------------- Writes ----------------------------------
    def create(self, data: ProjectCreate, actor: User) -> Project:
        """Create a project. Names must be unique (ignoring upper/lower case)."""
        self._ensure_name_free(data.name)
        project = Project(**data.model_dump(), created_by_id=actor.id)
        self.db.add(project)
        self.db.flush()
        record_event(
            self.db,
            actor,
            "project.created",
            f'{actor.full_name} created project "{project.name}"',
            "project",
            project.id,
        )
        self.db.commit()
        self.db.refresh(project)
        return project

    def update(self, project_id: int, data: ProjectUpdate, actor: User | None = None) -> Project:
        """Change a project. Only the fields that were sent are changed."""
        project = self.get(project_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("name"):
            self._ensure_name_free(changes["name"], ignore_project_id=project.id)
        for field, value in changes.items():
            # name and status can't be blank; description and deadline may be cleared.
            if value is None and field in ("name", "status"):
                continue
            setattr(project, field, value)
        if changes:
            who = actor.full_name if actor else "An admin"
            fields = ", ".join(sorted(f.replace("_", " ") for f in changes))
            record_event(
                self.db,
                actor,
                "project.updated",
                f'{who} updated project "{project.name}": {fields}',
                "project",
                project.id,
            )
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project_id: int, actor: User | None = None) -> None:
        """Delete a project. Its tasks (and their history) are deleted with it."""
        project = self.get(project_id)
        who = actor.full_name if actor else "An admin"
        record_event(self.db, actor, "project.deleted", f'{who} deleted project "{project.name}" and its tasks')
        self.db.delete(project)
        self.db.commit()

    # -------------------------------- Helpers ---------------------------------
    def _ensure_name_free(self, name: str, ignore_project_id: int | None = None) -> None:
        """Raise ConflictError if another project already uses this name."""
        existing = self.db.scalar(select(Project).where(func.lower(Project.name) == name.lower()))
        if existing is not None and existing.id != ignore_project_id:
            raise ConflictError(f"A project named '{name}' already exists")

    def _with_stats(self, projects: list[Project], viewer: User) -> list[ProjectOut]:
        """
        Attach task counts to each project using ONE grouped query,
        instead of one query per project (avoids the "N+1 queries" problem).
        """
        if not projects:
            return []

        counts_query = (
            select(Task.project_id, Task.status, func.count(Task.id))
            .where(Task.project_id.in_([p.id for p in projects]))
            .group_by(Task.project_id, Task.status)
        )
        if not viewer.is_admin:
            counts_query = counts_query.where(Task.assignee_id == viewer.id)

        # counts[project_id][status] = number of tasks
        counts: dict[int, dict[TaskStatus, int]] = defaultdict(dict)
        for project_id, status, count in self.db.execute(counts_query):
            counts[project_id][status] = count

        results = []
        for project in projects:
            by_status = counts[project.id]
            total = sum(by_status.values())
            completed = by_status.get(TaskStatus.COMPLETED, 0)
            out = ProjectOut.model_validate(project)
            out.task_count = total
            out.completed_count = completed
            out.in_progress_count = by_status.get(TaskStatus.IN_PROGRESS, 0)
            out.review_count = by_status.get(TaskStatus.REVIEW, 0)
            out.todo_count = by_status.get(TaskStatus.TODO, 0)
            out.progress_percent = round(completed * 100 / total) if total else 0
            results.append(out)
        return results
