"""
Database models. Importing this package registers every table with SQLAlchemy.

Relationships:
    User 1 ──< Task        (a user can be assigned many tasks)
    Project 1 ──< Task     (a project has many tasks; deleting it deletes them)
    Task 1 ──< TaskActivity (each task keeps its own change history)
    Task 1 ──< TaskComment  (a discussion thread on each task)
    User 1 ──< Notification (the messages behind the bell)
    InfraAlert >── Task     (a Nutanix alert and the task created for it)
    AuditEvent >── User     (the company-wide "who did what" log)
    Attachment >── Project | Task (an uploaded file; the bytes live in file storage)
    Project 1 ──< ProjectMember >── User (people added to a project)
    Project 1 ──< Issue ──< IssueComment / IssueEvent (issue tracking)
"""

from app.models.activity import TaskActivity
from app.models.attachment import Attachment
from app.models.audit import AuditEvent
from app.models.base import ProjectStatus, TaskPriority, TaskStatus, UserRole
from app.models.comment import TaskComment
from app.models.infra_alert import AlertSeverity, AlertState, InfraAlert
from app.models.issue import ISSUE_TRANSITIONS, Issue, IssueComment, IssueEvent, IssueSeverity, IssueStatus
from app.models.notification import Notification, NotificationKind
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User

__all__ = [
    "Attachment",
    "AlertSeverity",
    "AuditEvent",
    "AlertState",
    "InfraAlert",
    "ISSUE_TRANSITIONS",
    "Issue",
    "IssueComment",
    "IssueEvent",
    "IssueSeverity",
    "IssueStatus",
    "Notification",
    "NotificationKind",
    "Project",
    "ProjectMember",
    "ProjectStatus",
    "Task",
    "TaskActivity",
    "TaskComment",
    "TaskPriority",
    "TaskStatus",
    "User",
    "UserRole",
]
