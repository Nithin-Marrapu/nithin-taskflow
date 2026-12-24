"""
Database models. Importing this package registers every table with SQLAlchemy.

Relationships:
    User 1 ──< Task        (a user can be assigned many tasks)
    Project 1 ──< Task     (a project has many tasks; deleting it deletes them)
    Task 1 ──< TaskActivity (each task keeps its own change history)
"""

from app.models.activity import TaskActivity
from app.models.base import ProjectStatus, TaskPriority, TaskStatus, UserRole
from app.models.project import Project
from app.models.task import Task
from app.models.user import User

__all__ = [
    "Project",
    "ProjectStatus",
    "Task",
    "TaskActivity",
    "TaskPriority",
    "TaskStatus",
    "User",
    "UserRole",
]
