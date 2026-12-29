"""
Business logic for task comments, including @mentions.

Who can comment: anyone who can see the task (admins, and the employee it is
assigned to).

Who gets notified when a comment is added:
    - people @mentioned in it (only if they can open the task),
    - the task's assignee, and the admin who created the task.
The author is never notified about their own comment.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.realtime import hub
from app.models import NotificationKind, Task, TaskActivity, TaskComment, User
from app.services.audit_service import record_event
from app.services.base import BaseService
from app.services.notification_service import NotificationService, active_admin_ids
from app.services.project_service import ProjectService
from app.services.task_service import TaskService

# "@ravi", "@Priya." → "ravi", "priya". Letters, digits, dots, underscores and dashes.
MENTION_PATTERN = re.compile(r"@([A-Za-z0-9._-]+)")


class CommentService(BaseService):
    """List and add comments on a task."""

    def list_comments(self, task_id: int, viewer: User) -> list[TaskComment]:
        """The discussion on a task, oldest first (like a chat)."""
        TaskService(self.db).get(task_id, viewer)  # permission check (404 if not allowed)
        query = (
            select(TaskComment)
            .where(TaskComment.task_id == task_id)
            .options(joinedload(TaskComment.author))
            .order_by(TaskComment.created_at, TaskComment.id)
        )
        return list(self.db.scalars(query))

    def add(self, task_id: int, body: str, author: User) -> TaskComment:
        """Add a comment, log it in the task history and notify the right people."""
        task = TaskService(self.db).get(task_id, author)
        ProjectService.ensure_not_archived(task.project)  # archived projects are read-only
        comment = TaskComment(task_id=task.id, author_id=author.id, body=body)
        self.db.add(comment)
        self.db.add(
            TaskActivity(
                task_id=task.id, actor_id=author.id, action="commented", message=f"{author.full_name} commented"
            )
        )

        notifier = NotificationService(self.db)
        mentioned = self._mentioned_users(body, task)
        tagged = f" (mentioned {', '.join(u.full_name for u in mentioned)})" if mentioned else ""
        record_event(
            self.db, author, "comment.added", f'{author.full_name} commented on "{task.title}"{tagged}', "task", task.id
        )
        for user in mentioned:
            if user.id != author.id:
                notifier.notify(
                    user.id, NotificationKind.MENTION, f'{author.full_name} mentioned you on "{task.title}"', task.id
                )
        for user_id in self._followers(task):
            if user_id != author.id and user_id not in {u.id for u in mentioned}:
                notifier.notify(
                    user_id, NotificationKind.COMMENT, f'{author.full_name} commented on "{task.title}"', task.id
                )

        self.db.commit()
        self.db.refresh(comment)

        # Live: bells refresh, and anyone looking at this task sees the new comment.
        notifier.send_live_updates()
        hub.publish([*active_admin_ids(self.db), task.assignee_id or 0], {"type": "comment", "task_id": task.id})
        return comment

    # -------------------------------- Helpers ---------------------------------
    def _mentioned_users(self, body: str, task: Task) -> list[User]:
        """
        Find the people @mentioned in a comment.

        "@ravi" matches a first name ("Ravi Kumar") or the start of an email
        ("ravi@company.com"), ignoring case. Only active people who can open the
        task are returned (admins, or the task's assignee), so nobody gets a
        notification they can't click.
        """
        handles = {handle.lower().rstrip(".") for handle in MENTION_PATTERN.findall(body)}
        if not handles:
            return []
        people = self.db.scalars(select(User).where(User.is_active.is_(True)))
        return [
            person
            for person in people
            if _handles_of(person) & handles and (person.is_admin or person.id == task.assignee_id)
        ]

    @staticmethod
    def _followers(task: Task) -> set[int]:
        """People who care about every comment on a task: its assignee and its creator."""
        return {user_id for user_id in (task.assignee_id, task.created_by_id) if user_id}


def _handles_of(person: User) -> set[str]:
    """The @names a person answers to: their first name and their email's first part."""
    first_name = person.full_name.split()[0].lower()
    email_name = person.email.split("@")[0].lower()
    return {first_name, email_name}
