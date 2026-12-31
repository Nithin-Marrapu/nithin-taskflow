"""
Business logic for issue tracking.

Who can do what (a "member" of a project is an admin, or an employee with a task in it):
    - See a project's issues ........ members, plus whoever raised or owns an issue
    - Raise an issue ................ members
    - Edit title/description/severity/task/assignee ... admins and the reporter
    - Change status ................. admins, the reporter and the assignee
    - Close ......................... admins and the reporter (they confirm the fix)
    - Comment ....................... anyone who can see the issue
    - Delete ........................ admins (checked by the route)
Archived projects are read-only: no new issues, edits, status changes or comments.

Status changes must follow ISSUE_TRANSITIONS (e.g. closed → open is "reopen";
closed → resolved is refused). Every change is written to the issue's history,
the company Activity log, and notifies the people involved.
"""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.core.realtime import hub
from app.models import (
    ISSUE_TRANSITIONS,
    Issue,
    IssueComment,
    IssueEvent,
    IssueSeverity,
    IssueStatus,
    NotificationKind,
    Project,
    Task,
    User,
    UserRole,
)
from app.models.base import utcnow
from app.schemas.issue import IssueCounts, IssueCreate, IssueOut, IssueStatusChange, IssueUpdate
from app.services.audit_service import record_event
from app.services.base import BaseService
from app.services.notification_service import NotificationService, active_admin_ids
from app.services.project_service import ProjectService, member_project_ids

STATUS_LABELS = {
    IssueStatus.OPEN: "Open",
    IssueStatus.IN_PROGRESS: "In progress",
    IssueStatus.RESOLVED: "Resolved",
    IssueStatus.CLOSED: "Closed",
}
SEVERITY_ORDER = {IssueSeverity.CRITICAL: 0, IssueSeverity.HIGH: 1, IssueSeverity.MEDIUM: 2, IssueSeverity.LOW: 3}


class IssueService(BaseService):
    """Raise, list, edit, move and discuss issues."""

    def __init__(self, db) -> None:
        super().__init__(db)
        self.notifier = NotificationService(db)

    # --------------------------------- Reads ----------------------------------
    def get(self, issue_id: int, viewer: User) -> Issue:
        """One issue, or 404 if it doesn't exist or the viewer may not see it."""
        issue = self.db.scalar(self._base_query().where(Issue.id == issue_id))
        if issue is None or not self._can_view(issue, viewer):
            raise NotFoundError(f"Issue {issue_id} not found")
        return issue

    def list_issues(
        self,
        viewer: User,
        project_id: int | None = None,
        status: IssueStatus | None = None,
        severity: IssueSeverity | None = None,
        assignee_id: int | None = None,
        search: str | None = None,
        open_only: bool = False,
    ) -> tuple[list[Issue], IssueCounts]:
        """
        Issues the viewer can see, most urgent first (open before closed, then by severity, newest first).
        Also returns per-status counts for the same filters (ignoring the status filter itself).
        """
        query = self._base_query()
        if project_id is not None:
            project = ProjectService(self.db).get(project_id)
            if not ProjectService(self.db).can_view(project.id, viewer):
                raise NotFoundError(f"Project {project_id} not found")
            query = query.where(Issue.project_id == project_id)
        else:
            # Without a project: leave out archived projects, like the task lists do.
            query = query.where(Issue.project_id.in_(select(Project.id).where(Project.archived_at.is_(None))))
        if not viewer.is_admin:
            query = query.where(self._visible_to_employee(viewer))
        if severity is not None:
            query = query.where(Issue.severity == severity)
        if assignee_id is not None:
            query = query.where(Issue.assignee_id.is_(None) if assignee_id == 0 else Issue.assignee_id == assignee_id)
        if search:
            like = f"%{search.strip()}%"
            query = query.where(or_(Issue.title.ilike(like), Issue.description.ilike(like)))

        issues = list(self.db.scalars(query).unique())
        counts = IssueCounts(**{s.value: sum(1 for i in issues if i.status == s) for s in IssueStatus})
        if status is not None:
            issues = [i for i in issues if i.status == status]
        elif open_only:
            issues = [i for i in issues if i.is_open]
        issues.sort(key=lambda i: (not i.is_open, SEVERITY_ORDER[i.severity], -i.created_at.timestamp(), -i.id))
        return issues, counts

    def comments(self, issue_id: int, viewer: User) -> list[IssueComment]:
        issue = self.get(issue_id, viewer)
        query = select(IssueComment).options(joinedload(IssueComment.author)).where(IssueComment.issue_id == issue.id)
        return list(self.db.scalars(query.order_by(IssueComment.created_at, IssueComment.id)))

    def history(self, issue_id: int, viewer: User) -> list[IssueEvent]:
        issue = self.get(issue_id, viewer)
        query = select(IssueEvent).where(IssueEvent.issue_id == issue.id)
        return list(self.db.scalars(query.order_by(IssueEvent.created_at.desc(), IssueEvent.id.desc())))

    def to_out(self, issue: Issue, viewer: User) -> IssueOut:
        """API shape, including which statuses this viewer may move the issue to."""
        out = IssueOut.model_validate(issue)
        out.allowed_next = self.allowed_next(issue, viewer)
        return out

    def allowed_next(self, issue: Issue, user: User) -> list[IssueStatus]:
        """Statuses `user` may move the issue to right now (empty if they can't change it)."""
        if issue.project.is_archived or not self._can_change_status(issue, user):
            return []
        options = ISSUE_TRANSITIONS[issue.status]
        if not self._can_close(issue, user):
            options = options - {IssueStatus.CLOSED}
        return [s for s in IssueStatus if s in options]

    # -------------------------------- Writes ----------------------------------
    def create(self, project_id: int, data: IssueCreate, actor: User) -> Issue:
        """Raise an issue in a project (any member of the project)."""
        project = ProjectService(self.db).get(project_id)
        if not ProjectService(self.db).can_view(project.id, actor):
            raise NotFoundError(f"Project {project_id} not found")
        ProjectService.ensure_not_archived(project)
        task = self._check_task(data.task_id, project.id)
        assignee = self._check_assignee(data.assignee_id, project.id)

        issue = Issue(
            project_id=project.id,
            task_id=task.id if task else None,
            title=data.title,
            description=data.description,
            severity=data.severity,
            reporter_id=actor.id,
            assignee_id=assignee.id if assignee else None,
        )
        self.db.add(issue)
        self.db.flush()
        self._event(issue, actor, "created", f"{actor.full_name} raised this issue ({data.severity.value})")
        if assignee:
            self._event(issue, actor, "assigned", f"{actor.full_name} assigned it to {assignee.full_name}")
        record_event(
            self.db,
            actor,
            "issue.created",
            f'{actor.full_name} raised {data.severity.value} issue "{issue.title}" in "{project.name}"',
            "issue",
            issue.id,
        )

        # Who hears about it: admins, the assignee, and whoever owns the linked task.
        message = f'New {data.severity.value} issue in {project.name}: "{issue.title}"'
        self.notifier.notify_admins(NotificationKind.ISSUE_CREATED, message, skip=actor.id, issue_id=issue.id)
        if assignee and assignee.id != actor.id and assignee.role != UserRole.ADMIN:
            self.notifier.notify(
                assignee.id,
                NotificationKind.ISSUE_ASSIGNED,
                f'{actor.full_name} assigned you the issue "{issue.title}"',
                issue_id=issue.id,
            )
        if task and task.assignee_id and task.assignee_id not in (actor.id, issue.assignee_id):
            self.notifier.notify(
                task.assignee_id,
                NotificationKind.ISSUE_CREATED,
                f'An issue was raised on your task "{task.title}": "{issue.title}"',
                issue_id=issue.id,
            )
        return self._save(issue)

    def update(self, issue_id: int, data: IssueUpdate, actor: User) -> Issue:
        """Edit an issue's details (admins and the reporter)."""
        issue = self.get(issue_id, actor)
        ProjectService.ensure_not_archived(issue.project)
        if not (actor.is_admin or issue.reporter_id == actor.id):
            raise PermissionDeniedError("Only an admin or the person who raised the issue can edit it")

        changes = data.model_dump(exclude_unset=True)
        changed_fields = []
        for field in ("title", "description", "severity"):
            if field in changes and changes[field] is not None and changes[field] != getattr(issue, field):
                setattr(issue, field, changes[field])
                changed_fields.append(field)
        if "description" in changes and changes["description"] is None and issue.description:
            issue.description = None
            changed_fields.append("description")
        if "task_id" in changes and changes["task_id"] != issue.task_id:
            task = self._check_task(changes["task_id"], issue.project_id)
            issue.task_id = task.id if task else None
            changed_fields.append("linked task")
        if changed_fields:
            self._event(issue, actor, "updated", f"{actor.full_name} changed the {', '.join(changed_fields)}")
        if "assignee_id" in changes and changes["assignee_id"] != issue.assignee_id:
            self._assign(issue, changes["assignee_id"], actor)
        return self._save(issue)

    def change_status(self, issue_id: int, data: IssueStatusChange, actor: User) -> Issue:
        """Move an issue to another status, if the lifecycle and the actor's role allow it."""
        issue = self.get(issue_id, actor)
        ProjectService.ensure_not_archived(issue.project)
        if not self._can_change_status(issue, actor):
            raise PermissionDeniedError("Only an admin, the reporter or the assignee can change this issue's status")
        if data.status == issue.status:
            raise BusinessRuleError(f"The issue is already {STATUS_LABELS[issue.status]}")
        if data.status not in ISSUE_TRANSITIONS[issue.status]:
            allowed = ", ".join(STATUS_LABELS[s] for s in IssueStatus if s in ISSUE_TRANSITIONS[issue.status])
            raise BusinessRuleError(
                f"An issue can't go from {STATUS_LABELS[issue.status]} to {STATUS_LABELS[data.status]}. "
                f"Allowed next: {allowed}."
            )
        if data.status == IssueStatus.CLOSED and not self._can_close(issue, actor):
            raise PermissionDeniedError("Only an admin or the person who raised the issue can close it")

        old = issue.status
        reopening = old in (IssueStatus.RESOLVED, IssueStatus.CLOSED) and data.status == IssueStatus.OPEN
        issue.status = data.status
        # Keep the timestamps true to the current status.
        if data.status == IssueStatus.RESOLVED:
            issue.resolved_at = utcnow()
        if data.status == IssueStatus.CLOSED:
            issue.closed_at = utcnow()
        if data.status in (IssueStatus.OPEN, IssueStatus.IN_PROGRESS):
            issue.resolved_at = None
            issue.closed_at = None

        verb = (
            "reopened the issue" if reopening else f"moved it from {STATUS_LABELS[old]} to {STATUS_LABELS[data.status]}"
        )
        self._event(issue, actor, "status", f"{actor.full_name} {verb}")
        if data.note:
            self.db.add(IssueComment(issue_id=issue.id, author_id=actor.id, body=data.note.strip()))
        record_event(
            self.db, actor, "issue.status_changed", f'{actor.full_name} {verb} · "{issue.title}"', "issue", issue.id
        )

        # Tell the reporter and the assignee (not the person who did it).
        message = f'{actor.full_name} {verb}: "{issue.title}"'
        for user_id in {issue.reporter_id, issue.assignee_id} - {None, actor.id}:
            self.notifier.notify(user_id, NotificationKind.ISSUE_STATUS, message, issue_id=issue.id)
        return self._save(issue)

    def add_comment(self, issue_id: int, body: str, author: User) -> IssueComment:
        """Comment on an issue and tell the reporter and assignee."""
        issue = self.get(issue_id, author)
        ProjectService.ensure_not_archived(issue.project)
        comment = IssueComment(issue_id=issue.id, author_id=author.id, body=body.strip())
        self.db.add(comment)
        self._event(issue, author, "commented", f"{author.full_name} commented")
        message = f'{author.full_name} commented on "{issue.title}"'
        for user_id in {issue.reporter_id, issue.assignee_id} - {None, author.id}:
            self.notifier.notify(user_id, NotificationKind.ISSUE_COMMENT, message, issue_id=issue.id)
        issue.updated_at = utcnow()
        self._save(issue)
        self.db.refresh(comment)
        return comment

    def delete(self, issue_id: int, actor: User) -> None:
        """Delete an issue with its comments and history (admins only: checked by the route)."""
        issue = self.get(issue_id, actor)
        ProjectService.ensure_not_archived(issue.project)
        audience = self._audience(issue)
        record_event(self.db, actor, "issue.deleted", f'{actor.full_name} deleted issue "{issue.title}"')
        self.db.delete(issue)
        self.db.commit()
        hub.publish(audience, {"type": "issue_changed", "issue_id": issue_id})

    # -------------------------------- Helpers ---------------------------------
    def _base_query(self):
        return select(Issue).options(
            joinedload(Issue.project),
            joinedload(Issue.task),
            joinedload(Issue.reporter),
            joinedload(Issue.assignee),
        )

    def _visible_to_employee(self, user: User):
        """SQL condition: the issue is in a project the user belongs to, or they raised/own it."""
        return or_(
            Issue.project_id.in_(member_project_ids(user.id)),
            Issue.reporter_id == user.id,
            Issue.assignee_id == user.id,
        )

    def _can_view(self, issue: Issue, user: User) -> bool:
        if user.is_admin or user.id in (issue.reporter_id, issue.assignee_id):
            return True
        return ProjectService(self.db).can_view(issue.project_id, user)

    @staticmethod
    def _can_change_status(issue: Issue, user: User) -> bool:
        return user.is_admin or user.id in (issue.reporter_id, issue.assignee_id)

    @staticmethod
    def _can_close(issue: Issue, user: User) -> bool:
        return user.is_admin or user.id == issue.reporter_id

    def _check_task(self, task_id: int | None, project_id: int) -> Task | None:
        """The linked task must exist and be in the same project."""
        if task_id is None:
            return None
        task = self.db.get(Task, task_id)
        if task is None or task.project_id != project_id:
            raise BusinessRuleError("The linked task must be a task in the same project")
        return task

    def _check_assignee(self, user_id: int | None, project_id: int) -> User | None:
        """Issues go to an active admin, or an active employee who is a member of the project."""
        if user_id is None:
            return None
        user = self.db.get(User, user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} not found")
        if not user.is_active:
            raise BusinessRuleError(f"{user.full_name} is deactivated and can't be assigned issues")
        if not ProjectService(self.db).can_view(project_id, user):
            raise BusinessRuleError(f"{user.full_name} isn't a member of this project. Add them under Members first.")
        return user

    def _assign(self, issue: Issue, user_id: int | None, actor: User) -> None:
        """Change who owns the issue, log it and tell the new owner."""
        assignee = self._check_assignee(user_id, issue.project_id)
        issue.assignee_id = assignee.id if assignee else None
        if assignee is None:
            self._event(issue, actor, "assigned", f"{actor.full_name} unassigned the issue")
            return
        self._event(issue, actor, "assigned", f"{actor.full_name} assigned it to {assignee.full_name}")
        record_event(
            self.db,
            actor,
            "issue.assigned",
            f'{actor.full_name} assigned issue "{issue.title}" to {assignee.full_name}',
            "issue",
            issue.id,
        )
        if assignee.id != actor.id:
            self.notifier.notify(
                assignee.id,
                NotificationKind.ISSUE_ASSIGNED,
                f'{actor.full_name} assigned you the issue "{issue.title}"',
                issue_id=issue.id,
            )

    def _event(self, issue: Issue, actor: User, action: str, message: str) -> None:
        self.db.add(IssueEvent(issue_id=issue.id, actor_id=actor.id, action=action, message=message[:500]))

    def _audience(self, issue: Issue) -> list[int]:
        """Everyone whose screens show this issue: admins, the reporter and the assignee."""
        return [*active_admin_ids(self.db), issue.reporter_id or 0, issue.assignee_id or 0]

    def _save(self, issue: Issue) -> Issue:
        """Commit, then refresh bells and every open issue screen."""
        self.db.commit()
        self.notifier.send_live_updates()
        hub.publish(self._audience(issue), {"type": "issue_changed", "issue_id": issue.id})
        return self.db.scalar(self._base_query().where(Issue.id == issue.id).execution_options(populate_existing=True))

    def open_count_for_task(self, task_id: int) -> int:
        """Open issues linked to a task (shown on the task)."""
        query = select(func.count(Issue.id)).where(
            Issue.task_id == task_id, Issue.status.in_([IssueStatus.OPEN, IssueStatus.IN_PROGRESS])
        )
        return self.db.scalar(query) or 0
