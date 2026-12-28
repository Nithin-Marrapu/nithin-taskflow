"""
Services: the business logic layer.

    Route (HTTP)  →  Service (rules)  →  Model (database)

Each service is a small class that receives a database session and exposes
clear methods such as `TaskService.create(...)` or `DashboardService.summary(...)`.
"""

from app.services.ai_service import AiService
from app.services.audit_service import AuditService
from app.services.chart_service import ChartService
from app.services.comment_service import CommentService
from app.services.dashboard_service import DashboardService
from app.services.leaderboard_service import LeaderboardService
from app.services.notification_service import NotificationService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService
from app.services.user_service import UserService

__all__ = [
    "AiService",
    "AuditService",
    "ChartService",
    "CommentService",
    "DashboardService",
    "LeaderboardService",
    "NotificationService",
    "ProjectService",
    "TaskService",
    "UserService",
]
