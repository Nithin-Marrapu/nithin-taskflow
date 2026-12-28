"""Schemas for the AI helper."""

from datetime import date
from typing import Literal

from pydantic import Field

from app.models import TaskPriority
from app.schemas.common import ApiModel

# Where an answer came from: the local LLM, or the built-in rules (always available).
AiSource = Literal["ollama", "rules"]


class AiTaskRequest(ApiModel):
    """A task described in plain English, e.g. "Fix login bug, high priority, Ravi, due Friday"."""

    text: str = Field(min_length=3, max_length=500)
    project_id: int | None = None  # if the user already picked a project


class TaskDraft(ApiModel):
    """
    A task the AI filled in from the sentence. Nothing is saved yet:
    the frontend opens the normal task form with these values so a person can check them.
    """

    title: str
    priority: TaskPriority
    due_date: date | None
    assignee_id: int | None
    assignee_name: str | None
    project_id: int | None
    project_name: str | None
    source: AiSource


class ProjectSummary(ApiModel):
    """A short written status update for a project."""

    project_id: int
    summary: str  # 2-3 sentences
    highlights: list[str]  # the facts behind it, one per line
    source: AiSource
