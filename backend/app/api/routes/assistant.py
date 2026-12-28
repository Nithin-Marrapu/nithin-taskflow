"""
Kairo Assistant endpoint: POST /api/assistant/chat

Send the conversation; get back an answer, the tasks it talked about, and any
suggested actions (create a task, change a status) for the user to confirm.
Uses Ollama with tool calling when OLLAMA_URL is set, otherwise built-in rules.
"""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.assistant import AssistantReply, AssistantRequest
from app.services.assistant_service import AssistantService

router = APIRouter(prefix="/assistant", tags=["Assistant"])


@router.post("/chat", response_model=AssistantReply)
def chat(data: AssistantRequest, db: DbSession, user: CurrentUser):
    """Answer the last message, using only data the user is allowed to see."""
    return AssistantService(db).chat(data.messages, viewer=user)
