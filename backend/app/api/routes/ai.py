"""
AI helper endpoints.

    POST /api/ai/task-draft            sentence → filled-in task (admin, nothing saved)
    GET  /api/ai/projects/{id}/summary  written status update for a project

Uses a local LLM through Ollama when OLLAMA_URL is set, otherwise built-in rules.
The `source` field in every answer says which one was used.
"""

from fastapi import APIRouter

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.schemas.ai import AiTaskRequest, ProjectSummary, TaskDraft
from app.services import AiService

router = APIRouter(prefix="/ai", tags=["AI helper"])


@router.post("/task-draft", response_model=TaskDraft)
def draft_task(data: AiTaskRequest, db: DbSession, _admin: AdminUser):
    """
    Turn a sentence like "Fix login bug, high priority, Ravi, due Friday" into a task.
    Nothing is saved: the frontend shows it in the task form to confirm.
    """
    return AiService(db).draft_task(data.text, project_id=data.project_id)


@router.get("/projects/{project_id}/summary", response_model=ProjectSummary)
def project_summary(project_id: int, db: DbSession, user: CurrentUser):
    """A 2-3 sentence status update for a project, plus the facts behind it."""
    return AiService(db).summarize_project(project_id, viewer=user)
