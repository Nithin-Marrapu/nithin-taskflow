"""The web layer: dependencies and routes. Combines every router under `/api`."""

from fastapi import APIRouter

from app.api.routes import (
    ai,
    assistant,
    attachments,
    audit,
    auth,
    brief,
    dashboard,
    infra,
    issues,
    notifications,
    projects,
    realtime,
    tasks,
    teams,
    users,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(attachments.router)
api_router.include_router(issues.router)
api_router.include_router(dashboard.router)
api_router.include_router(notifications.router)
api_router.include_router(ai.router)
api_router.include_router(assistant.router)
api_router.include_router(infra.router)
api_router.include_router(audit.router)
api_router.include_router(brief.router)
api_router.include_router(teams.router)
api_router.include_router(realtime.router)
