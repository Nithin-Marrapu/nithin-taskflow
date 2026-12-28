"""Schemas for smart assignee suggestions."""

from app.schemas.common import ApiModel


class AssigneeSuggestion(ApiModel):
    """One suggested person for a task, with the reasons in plain words."""

    user_id: int
    full_name: str
    job_title: str | None
    score: float
    open_tasks: int
    reasons: list[str]  # e.g. ["4 similar tasks done", "Job title fits (Linux Administrator)", "2 open tasks"]
    best: bool  # the top suggestion
