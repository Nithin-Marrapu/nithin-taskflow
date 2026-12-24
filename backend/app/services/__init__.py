"""
Services: the business logic layer.

    Route (HTTP)  →  Service (rules)  →  Model (database)

Each service is a small class that receives a database session and exposes
clear methods such as `TaskService.create(...)` or `DashboardService.summary(...)`.
"""

from app.services.dashboard_service import DashboardService
from app.services.leaderboard_service import LeaderboardService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService
from app.services.user_service import UserService

__all__ = ["DashboardService", "LeaderboardService", "ProjectService", "TaskService", "UserService"]
