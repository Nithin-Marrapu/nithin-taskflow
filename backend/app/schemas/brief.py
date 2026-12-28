"""Schemas for the morning brief."""

from datetime import datetime

from app.schemas.common import ApiModel


class BriefItem(ApiModel):
    """One line of the brief, optionally about one task (the UI links it)."""

    text: str
    task_id: int | None = None


class BriefSection(ApiModel):
    """A headed group of lines, e.g. '⏰ Overdue'."""

    title: str
    icon: str
    items: list[BriefItem]


class BriefOut(ApiModel):
    """The whole brief, plus the same thing as plain text for copying."""

    greeting: str  # "Good morning, Akmal."
    headline: str  # the one-line summary (or Ollama's friendlier version)
    sections: list[BriefSection]
    text: str  # plain text, ready to paste into Teams, Slack or email
    source: str  # "rules" or "ollama" (who wrote the headline)
    scope: str  # "team" (admins) or "personal" (employees)
    generated_at: datetime


class BriefShareResult(ApiModel):
    """After sending the brief to Teams."""

    sent: bool
    message: str
