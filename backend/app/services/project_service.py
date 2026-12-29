"""
Business logic for projects: create, list with progress, update, archive/restore and delete.

Archive rules (what "archived" means):
    - The project and ALL its tasks, comments, history and attachments are kept.
    - It disappears from the active project list, the board, the All Tasks list and the
      dashboard, and shows up in the separate archived list instead.
    - It is read-only: no new tasks, and existing tasks can't be edited, moved, deleted or
      commented on. Viewing and downloading still work.
    - Restoring puts everything back exactly as it was.
    - Only admins can archive or restore. The Nutanix Ops project (alert tasks) can't be archived.
"""

from collections import defaultdict

from sqlalchemy import func, select

from app.core.exceptions import BusinessRuleError, ConflictError
from app.models import Project, ProjectStatus, Task, TaskStatus, User
from app.models.base import utcnow
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.audit_service import record_event
from app.services.base import BaseService

# The project that Nutanix alert tasks are created in (see infra_service.PROJECT_NAME).
SYSTEM_PROJECT = "Nutanix Ops"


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
        self,
        viewer: User,
        search: str | None = None,
        status: ProjectStatus | None = None,
        archived: bool = False,
    ) -> list[ProjectOut]:
        """
        List projects with their progress.

        - Admins see every project.
        - Employees see only projects where they have at least one task.
        - `archived=False` (default) gives active projects; `archived=True` gives the archive,
          most recently archived first.
        """
        if archived:
            query = select(Project).where(Project.archived_at.is_not(None))
            query = query.order_by(Project.archived_at.desc(), Project.id.desc())
        else:
            query = select(Project).where(Project.archived_at.is_(None))
            query = query.order_by(Project.created_at.desc(), Project.id.desc())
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
        """Change a project. Only the fields that were sent are changed (not while archived)."""
        project = self.get(project_id)
        self.ensure_not_archived(project)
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

    def archive(self, project_id: int, actor: User) -> Project:
        """Put a project in the archive, remembering who did it and when."""
        project = self.get(project_id)
        if project.is_archived:
            raise ConflictError(f'"{project.name}" is already archived')
        if project.name == SYSTEM_PROJECT:
            raise BusinessRuleError(f'"{SYSTEM_PROJECT}" receives Nutanix alerts and can\'t be archived')
        project.archived_at = utcnow()
        project.archived_by_id = actor.id
        open_tasks = self.db.scalar(
            select(func.count(Task.id)).where(Task.project_id == project.id, Task.status != TaskStatus.COMPLETED)
        )
        summary = f'{actor.full_name} archived project "{project.name}" ({open_tasks} open tasks kept read-only)'
        record_event(self.db, actor, "project.archived", summary, "project", project.id)
        self.db.commit()
        self.db.refresh(project)
        return project

    def restore(self, project_id: int, actor: User) -> Project:
        """Take a project out of the archive: it is active and editable again."""
        project = self.get(project_id)
        if not project.is_archived:
            raise ConflictError(f'"{project.name}" is not archived')
        project.archived_at = None
        project.archived_by_id = None
        summary = f'{actor.full_name} restored project "{project.name}" from the archive'
        record_event(self.db, actor, "project.restored", summary, "project", project.id)
        self.db.commit()
        self.db.refresh(project)
        return project

    @staticmethod
    def ensure_not_archived(project: Project) -> None:
        """Refuse a change to an archived project (409), with a message that says how to fix it."""
        if project.is_archived:
            raise ConflictError(f'"{project.name}" is archived and read-only. Restore it to make changes.')

    def delete(self, project_id: int, actor: User | None = None) -> None:
        """Delete a project. Its tasks (and their history) are deleted with it."""
        project = self.get(project_id)
        who = actor.full_name if actor else "An admin"
        record_event(self.db, actor, "project.deleted", f'{who} deleted project "{project.name}" and its tasks')

        from app.services.attachment_service import AttachmentService  # here to avoid a circular import

        files = AttachmentService(self.db).storage_keys_for(project_id=project.id)
        self.db.delete(project)
        self.db.commit()
        AttachmentService.remove_files(files)  # rows went with the project; now remove the files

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
