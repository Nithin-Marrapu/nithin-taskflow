"""Schemas for Kairo Assistant (the chat panel)."""

from typing import Literal

from pydantic import Field

from app.models import TaskStatus
from app.schemas.ai import AiSource, TaskDraft
from app.schemas.common import ApiModel
from app.schemas.task import TaskOut


class ChatMessage(ApiModel):
    """One line of the conversation, as the browser keeps it."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AssistantRequest(ApiModel):
    """The conversation so far; the last message is the new question."""

    messages: list[ChatMessage] = Field(min_length=1, max_length=20)


class AssistantAction(ApiModel):
    """
    Something the assistant suggests doing. Nothing happens until the person
    clicks Confirm; the browser then calls the normal API, with its normal checks.
    """

    kind: Literal["create_task", "update_status"]
    label: str  # button text, e.g. 'Mark "Upgrade AOS" as Completed'
    task_id: int | None = None  # for update_status
    status: TaskStatus | None = None  # for update_status
    draft: TaskDraft | None = None  # for create_task


class AssistantReply(ApiModel):
    """The assistant's answer, plus the tasks it talked about and any suggested actions."""

    reply: str
    tasks: list[TaskOut] = []  # shown as clickable cards under the answer
    actions: list[AssistantAction] = []
    source: AiSource
