"""
Business logic for tasks: create, assign, filter/search/sort, update status, delete.

Permission rules (who can do what):
    Admin    → full control over every task.
    Employee → can only see tasks assigned to them, and can only change their status.

After every change it also:
    - creates notifications (assigned to you / an employee moved a task), and
    - pushes a live "task_changed" event so open boards and lists refresh.
"""

from datetime import date

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import joinedload

from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.core.realtime import hub
from app.models import NotificationKind, Task, TaskActivity, TaskPriority, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.task import SortOrder, TaskCreate, TaskFilters, TaskSortField, TaskUpdate
from app.services.audit_service import record_event
from app.services.base import BaseService
from app.services.notification_service import NotificationService, active_admin_ids
from app.services.project_service import ProjectService

# Priority is stored as text, so we map it to numbers to sort it correctly
# (otherwise alphabetical order would give high < low < medium).
PRIORITY_RANK = case(
    {TaskPriority.HIGH: 3, TaskPriority.MEDIUM: 2, TaskPriority.LOW: 1},
    value=Task.priority,
)

STATUS_LABELS = {
    TaskStatus.TODO: "To Do",
    TaskStatus.IN_PROGRESS: "In Progress",
    TaskStatus.REVIEW: "Review",
    TaskStatus.COMPLETED: "Completed",
}


class TaskService(BaseService):
    """Create, list, update and delete tasks, applying the permission rules above."""

    def __init__(self, db) -> None:
        """Keep the session and a notifier that shares it (so both save in one commit)."""
        super().__init__(db)
        self.notifier = NotificationService(db)

    # --------------------------------- Reads ----------------------------------
    def get(self, task_id: int, viewer: User) -> Task:
        """Fetch one task, checking the viewer is allowed to see it."""
        task = self._get_or_404(Task, task_id, "Task")
        self._ensure_can_view(task, viewer)
        return task

    def list_tasks(self, filters: TaskFilters, viewer: User) -> tuple[list[Task], int]:
        """
        Return (one page of tasks, total number of matching tasks).

        Filters, search and sorting are all done in the database, so this stays
        fast even with thousands of tasks.
        """
        if filters.due_from and filters.due_to and filters.due_from > filters.due_to:
            raise BusinessRuleError("'Due from' must be on or before 'Due to'")

        query = select(Task)

        # Employees never see other people's tasks, whatever filters they send.
        if not viewer.is_admin:
            query = query.where(Task.assignee_id == viewer.id)

        query = self._apply_filters(query, filters)
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0

        query = self._apply_sorting(query, filters)
        query = (
            query.options(joinedload(Task.project), joinedload(Task.assignee))  # load related rows in the same query
            .limit(filters.limit)
            .offset(filters.offset)
        )
        return list(self.db.scalars(query).unique()), total

    def list_activity(self, task_id: int, viewer: User) -> list[TaskActivity]:
        """The change history of one task, newest first."""
        self.get(task_id, viewer)  # permission check
        query = (
            select(TaskActivity)
            .where(TaskActivity.task_id == task_id)
            .options(joinedload(TaskActivity.actor))
            .order_by(TaskActivity.created_at.desc(), TaskActivity.id.desc())
        )
        return list(self.db.scalars(query))

    # -------------------------------- Writes ----------------------------------
    def create(self, project_id: int, data: TaskCreate, actor: User) -> Task:
        """Create a task inside a project and (optionally) assign it to an employee."""
        project = ProjectService(self.db).get(project_id)
        assignee = self._resolve_assignee(data.assignee_id)

        task = Task(
            project_id=project.id,
            title=data.title,
            description=data.description,
            status=data.status,
            priority=data.priority,
            due_date=data.due_date,
            assignee_id=assignee.id if assignee else None,
            created_by_id=actor.id,
            completed_at=utcnow() if data.status == TaskStatus.COMPLETED else None,
        )
        self.db.add(task)
        self.db.flush()  # gives the task its id before we log activity

        self._log(task, actor, "created", f"{actor.full_name} created this task")
        if assignee:
            self._log(task, actor, "assigned", f"Assigned to {assignee.full_name}")
            self._notify_assigned(task, assignee, actor)

        self.db.commit()
        self.db.refresh(task)
        self._send_live_updates(task)
        return task

    def update(self, task_id: int, data: TaskUpdate, actor: User) -> Task:
        """
        Update a task.

        Admins may change any field. Employees may only change the status of
        their own tasks; anything else is refused with 403.
        """
        task = self.get(task_id, actor)
        previous_assignee_id = task.assignee_id  # they must hear about it if the task moves away
        changes = data.model_dump(exclude_unset=True)

        if not actor.is_admin:
            not_allowed = set(changes) - {"status"}
            if not_allowed:
                raise PermissionDeniedError(
                    f"Employees can only change task status, not: {', '.join(sorted(not_allowed))}"
                )

        if "status" in changes and changes["status"] is not None:
            self._change_status(task, changes.pop("status"), actor)
        if "assignee_id" in changes:
            self._change_assignee(task, changes.pop("assignee_id"), actor)

        # Remaining simple fields: title, description, priority, due_date.
        edited = []
        for field, value in changes.items():
            if value is None and field in ("title", "priority", "status"):
                continue  # these can't be blank
            if getattr(task, field) != value:
                setattr(task, field, value)
                edited.append(field.replace("_", " "))
        if edited:
            self._log(task, actor, "updated", f"{actor.full_name} updated {', '.join(edited)}")

        self.db.commit()
        self.db.refresh(task)
        self._send_live_updates(task, also_notify=previous_assignee_id)
        return task

    def delete(self, task_id: int, actor: User) -> None:
        """Delete a task (and its history). Admin only: checked by the route."""
        task = self.get(task_id, actor)
        assignee_id = task.assignee_id
        record_event(self.db, actor, "task.deleted", f'{actor.full_name} deleted task "{task.title}"')
        self.db.delete(task)
        self.db.commit()
        hub.publish([*active_admin_ids(self.db), assignee_id or 0], {"type": "task_changed", "task_id": task_id})

    # -------------------------------- Helpers ---------------------------------
    def _ensure_can_view(self, task: Task, viewer: User) -> None:
        """Employees may only see tasks assigned to them."""
        if not viewer.is_admin and task.assignee_id != viewer.id:
            # 404, not 403: don't reveal that someone else's task exists.
            raise NotFoundError(f"Task {task.id} not found")

    def _resolve_assignee(self, assignee_id: int | None) -> User | None:
        """Check the person a task is assigned to exists, is active and is an employee."""
        if assignee_id is None:
            return None
        user = self.db.get(User, assignee_id)
        if user is None:
            raise NotFoundError(f"User {assignee_id} not found")
        if not user.is_active:
            raise BusinessRuleError(f"{user.full_name} is deactivated and cannot be assigned tasks")
        if user.role != UserRole.EMPLOYEE:
            raise BusinessRuleError("Tasks can only be assigned to employees")
        return user

    def _change_status(self, task: Task, new_status: TaskStatus, actor: User) -> None:
        """Change status, keep completed_at in sync and record it in the history."""
        if new_status == task.status:
            return
        old_label, new_label = STATUS_LABELS[task.status], STATUS_LABELS[new_status]
        task.status = new_status
        task.completed_at = utcnow() if new_status == TaskStatus.COMPLETED else None
        self._log(task, actor, "status_changed", f"{actor.full_name} moved it from {old_label} to {new_label}")
        if not actor.is_admin:
            # Admins want to know when employees make progress.
            self.notifier.notify_admins(
                NotificationKind.STATUS_CHANGED, f'{actor.full_name} moved "{task.title}" to {new_label}', task.id
            )

    def _change_assignee(self, task: Task, assignee_id: int | None, actor: User) -> None:
        """Re-assign (or un-assign) a task and record it in the history."""
        if assignee_id == task.assignee_id:
            return
        assignee = self._resolve_assignee(assignee_id)
        task.assignee_id = assignee.id if assignee else None
        message = f"Assigned to {assignee.full_name}" if assignee else "Unassigned"
        self._log(task, actor, "assigned", f"{message} by {actor.full_name}")
        if assignee:
            self._notify_assigned(task, assignee, actor)

    def _notify_assigned(self, task: Task, assignee: User, actor: User) -> None:
        """Tell an employee a task was assigned to them (not if they assigned it themselves)."""
        if assignee.id != actor.id:
            self.notifier.notify(
                assignee.id, NotificationKind.ASSIGNED, f'{actor.full_name} assigned you "{task.title}"', task.id
            )

    def _send_live_updates(self, task: Task, also_notify: int | None = None) -> None:
        """
        After saving: refresh the bell of everyone notified, and tell every
        screen that shows this task (admins, its assignee, its old assignee) to reload.
        """
        self.notifier.send_live_updates()
        audience = [*active_admin_ids(self.db), task.assignee_id or 0, also_notify or 0]
        hub.publish(audience, {"type": "task_changed", "task_id": task.id})

    def _log(self, task: Task, actor: User, action: str, message: str) -> None:
        """
        Add one line to the task's history, and the same event to the company-wide
        audit log with the task's title for context (both saved with the same commit).
        """
        self.db.add(TaskActivity(task_id=task.id, actor_id=actor.id, action=action, message=message))
        record_event(self.db, actor, f"task.{action}", f'{message} · "{task.title}"', "task", task.id)

    @staticmethod
    def _apply_filters(query, filters: TaskFilters):
        """Add a WHERE clause for every filter the user set."""
        if filters.project_id is not None:
            query = query.where(Task.project_id == filters.project_id)
        if filters.status is not None:
            query = query.where(Task.status == filters.status)
        if filters.priority is not None:
            query = query.where(Task.priority == filters.priority)
        if filters.assignee_id is not None:
            # assignee_id = 0 means "unassigned tasks"
            if filters.assignee_id == 0:
                query = query.where(Task.assignee_id.is_(None))
            else:
                query = query.where(Task.assignee_id == filters.assignee_id)
        if filters.search:
            pattern = f"%{filters.search.strip()}%"
            query = query.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
        if filters.overdue_only:
            query = query.where(Task.due_date < date.today(), Task.status != TaskStatus.COMPLETED)
        # Due-date range: tasks without a due date never match a range.
        if filters.due_from is not None:
            query = query.where(Task.due_date >= filters.due_from)
        if filters.due_to is not None:
            query = query.where(Task.due_date <= filters.due_to)
        return query

    @staticmethod
    def _apply_sorting(query, filters: TaskFilters):
        """Sort by the chosen field; task id is a tie-breaker so the order is always stable."""
        column = {
            TaskSortField.CREATED_AT: Task.created_at,
            TaskSortField.PRIORITY: PRIORITY_RANK,
            TaskSortField.DUE_DATE: Task.due_date,
        }[filters.sort_by]

        # Tasks with no due date always go last, whatever the direction.
        # (Written this way because MySQL has no "NULLS LAST" keyword.)
        if filters.sort_by == TaskSortField.DUE_DATE:
            query = query.order_by(Task.due_date.is_(None))

        if filters.order == SortOrder.DESC:
            return query.order_by(column.desc(), Task.id.desc())
        return query.order_by(column.asc(), Task.id.asc())
