"""
Business logic for notifications (the 🔔 bell).

Other services call `notify(...)` while they work, then `send_live_updates()`
after their commit, so open browser tabs update straight away.

Due-date reminders ("due tomorrow", "overdue") are created when the user opens
their notifications, so no background job or scheduler is needed. Each task
gets each reminder only once.
"""

from datetime import date, timedelta

from sqlalchemy import func, select, update

from app.core.exceptions import NotFoundError
from app.core.realtime import hub
from app.models import Notification, NotificationKind, Task, TaskStatus, User, UserRole
from app.services.base import BaseService

# How many notifications the bell shows at most.
DEFAULT_LIMIT = 30


class NotificationService(BaseService):
    """Create, list and mark notifications as read."""

    def __init__(self, db) -> None:
        """Keep the session, plus the users to ping once the changes are saved."""
        super().__init__(db)
        self._recipients: set[int] = set()

    # -------------------------------- Creating --------------------------------
    def notify(
        self,
        user_id: int,
        kind: NotificationKind,
        message: str,
        task_id: int | None = None,
        issue_id: int | None = None,
    ) -> None:
        """Add a notification (saved with the caller's commit)."""
        self.db.add(Notification(user_id=user_id, kind=kind, message=message[:255], task_id=task_id, issue_id=issue_id))
        self._recipients.add(user_id)

    def notify_admins(
        self,
        kind: NotificationKind,
        message: str,
        task_id: int | None = None,
        skip: int = 0,
        issue_id: int | None = None,
    ) -> None:
        """Notify every active admin (except `skip`, usually the person who acted)."""
        for admin_id in active_admin_ids(self.db):
            if admin_id != skip:
                self.notify(admin_id, kind, message, task_id, issue_id)

    def send_live_updates(self) -> None:
        """After the commit: tell the recipients' open tabs to refresh their bell."""
        if self._recipients:
            hub.publish(self._recipients, {"type": "notification"})
            self._recipients.clear()

    # -------------------------------- Reading ---------------------------------
    def list_for(self, user: User, limit: int = DEFAULT_LIMIT) -> tuple[list[Notification], int]:
        """Return (newest notifications, number unread), adding any due-date reminders first."""
        if self._create_due_reminders(user):
            self.db.commit()

        query = (
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
        unread = self.db.scalar(
            select(func.count()).where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
        return list(self.db.scalars(query)), unread or 0

    # ------------------------------ Marking read ------------------------------
    def mark_read(self, notification_id: int, user: User) -> Notification:
        """Mark one of your own notifications as read."""
        notification = self.db.get(Notification, notification_id)
        if notification is None or notification.user_id != user.id:
            # Someone else's notification looks the same as a missing one.
            raise NotFoundError(f"Notification {notification_id} not found")
        notification.is_read = True
        self.db.commit()
        return notification

    def mark_all_read(self, user: User) -> int:
        """Mark all your notifications as read. Returns how many changed."""
        result = self.db.execute(
            update(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        self.db.commit()
        return result.rowcount or 0

    # -------------------------------- Helpers ---------------------------------
    def _create_due_reminders(self, user: User) -> int:
        """
        Add "due soon" / "overdue" reminders for the user's open tasks.

        Due soon = due today or tomorrow. Overdue = due date has passed.
        A task never gets the same reminder twice. Returns how many were added.
        """
        if user.role != UserRole.EMPLOYEE:
            return 0  # admins don't have tasks assigned to them

        today = date.today()
        open_tasks = self.db.scalars(
            select(Task).where(
                Task.assignee_id == user.id,
                Task.status != TaskStatus.COMPLETED,
                Task.due_date.is_not(None),
                Task.due_date <= today + timedelta(days=1),
            )
        )
        already_sent = set(
            self.db.execute(
                select(Notification.task_id, Notification.kind).where(
                    Notification.user_id == user.id,
                    Notification.kind.in_([NotificationKind.DUE_SOON, NotificationKind.OVERDUE]),
                )
            ).all()
        )

        added = 0
        for task in open_tasks:
            kind, message = _reminder_for(task, today)
            if (task.id, kind) not in already_sent:
                self.notify(user.id, kind, message, task.id)
                added += 1
        return added


def _reminder_for(task: Task, today: date) -> tuple[NotificationKind, str]:
    """Pick the right reminder and wording for one task."""
    if task.due_date < today:
        return NotificationKind.OVERDUE, f'"{task.title}" is overdue'
    when = "today" if task.due_date == today else "tomorrow"
    return NotificationKind.DUE_SOON, f'"{task.title}" is due {when}'


def active_admin_ids(db) -> list[int]:
    """Ids of every active admin (they get company-wide updates)."""
    return list(db.scalars(select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True))))
