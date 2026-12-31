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

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import NotificationKind, Project, ProjectMember, ProjectStatus, Task, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.project import ProjectCreate, ProjectMemberOut, ProjectOut, ProjectUpdate
from app.schemas.user import UserBrief
from app.services.audit_service import record_event
from app.services.base import BaseService


def member_project_ids(user_id: int):
    """
    SQL: ids of the projects a person belongs to: added as a member, or has a task there.
    Used everywhere an employee's view of projects is decided, so the rule lives in one place.
    """
    added = select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)
    with_task = select(Task.project_id).where(Task.assignee_id == user_id)
    return added.union(with_task)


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
        - Employees see projects they were added to, or have a task in.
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
            query = query.where(Project.id.in_(member_project_ids(viewer.id)))
        if search:
            query = query.where(Project.name.ilike(f"%{search}%"))
        if status is not None:
            query = query.where(Project.status == status)
        return self._with_stats(list(self.db.scalars(query)), viewer)

    def can_view(self, project_id: int, viewer: User) -> bool:
        """Admins can view any project; employees only ones they were added to or have a task in."""
        if viewer.is_admin:
            return True
        added = self.db.scalar(
            select(ProjectMember.id).where(ProjectMember.project_id == project_id, ProjectMember.user_id == viewer.id)
        )
        if added is not None:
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

    # ------------------------------- Members ------------------------------------
    def members(self, project_id: int, viewer: User) -> list[ProjectMemberOut]:
        """
        Everyone who can see the project besides admins: people added to it, plus
        employees with a task in it (marked via_task; they can't be removed while they have tasks).
        """
        self.get(project_id)
        if not self.can_view(project_id, viewer):
            raise NotFoundError(f"Project {project_id} not found")
        added = list(
            self.db.scalars(
                select(ProjectMember).where(ProjectMember.project_id == project_id).order_by(ProjectMember.added_at)
            )
        )
        result = {
            m.user_id: ProjectMemberOut(
                user=UserBrief.model_validate(m.user),
                job_title=m.user.job_title,
                added_at=m.added_at,
                added_by=UserBrief.model_validate(m.added_by) if m.added_by else None,
            )
            for m in added
        }
        task_people = self.db.scalars(
            select(User).where(User.id.in_(select(Task.assignee_id).where(Task.project_id == project_id)))
        )
        for person in task_people:
            if person.id in result:
                result[person.id].via_task = True
            else:
                result[person.id] = ProjectMemberOut(
                    user=UserBrief.model_validate(person), job_title=person.job_title, via_task=True
                )
        return sorted(result.values(), key=lambda m: m.user.full_name.lower())

    def add_member(self, project_id: int, user_id: int, actor: User) -> list[ProjectMemberOut]:
        """Add an active employee to a project (admins only: checked by the route) and tell them."""
        from app.services.notification_service import NotificationService  # avoid a circular import

        project = self.get(project_id)
        self.ensure_not_archived(project)
        person = self.db.get(User, user_id)
        if person is None:
            raise NotFoundError(f"User {user_id} not found")
        if person.role == UserRole.ADMIN:
            raise BusinessRuleError("Admins already see every project")
        if not person.is_active:
            raise BusinessRuleError(f"{person.full_name} is deactivated")
        exists = self.db.scalar(
            select(ProjectMember.id).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        )
        if exists:
            raise ConflictError(f"{person.full_name} is already a member of {project.name}")

        self.db.add(ProjectMember(project_id=project_id, user_id=user_id, added_by_id=actor.id))
        summary = f'{actor.full_name} added {person.full_name} to project "{project.name}"'
        record_event(self.db, actor, "project.member_added", summary, "project", project.id)
        notifier = NotificationService(self.db)
        notifier.notify(person.id, NotificationKind.PROJECT_ADDED, f'{actor.full_name} added you to "{project.name}"')
        self.db.commit()
        notifier.send_live_updates()
        return self.members(project_id, actor)

    def remove_member(self, project_id: int, user_id: int, actor: User) -> list[ProjectMemberOut]:
        """Remove someone who was added. People with tasks here stay members through their tasks."""
        project = self.get(project_id)
        self.ensure_not_archived(project)
        membership = self.db.scalar(
            select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        )
        if membership is None:
            raise NotFoundError("That person wasn't added to this project")
        name = membership.user.full_name
        self.db.delete(membership)
        summary = f'{actor.full_name} removed {name} from project "{project.name}"'
        record_event(self.db, actor, "project.member_removed", summary, "project", project.id)
        self.db.commit()
        return self.members(project_id, actor)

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

        # People per project (added members and task assignees, each counted once).
        ids = [p.id for p in projects]
        pairs = self.db.execute(
            select(ProjectMember.project_id, ProjectMember.user_id)
            .where(ProjectMember.project_id.in_(ids))
            .union(
                select(Task.project_id, Task.assignee_id).where(Task.project_id.in_(ids), Task.assignee_id.is_not(None))
            )
        ).all()
        member_counts: dict[int, int] = defaultdict(int)
        for project_id, _user_id in pairs:
            member_counts[project_id] += 1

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
            out.member_count = member_counts.get(project.id, 0)
            results.append(out)
        return results
