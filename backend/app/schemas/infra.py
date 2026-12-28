"""Schemas for the Nutanix Prism Central integration."""

from datetime import datetime

from pydantic import Field

from app.models import AlertSeverity, AlertState
from app.schemas.common import ApiModel


class InfraStatus(ApiModel):
    """Connection status shown at the top of the Nutanix Ops page."""

    mode: str  # "demo" or "live"
    prism_url: str | None
    last_sync: datetime | None
    last_error: str | None
    open_alerts: int
    resolved_alerts: int


class SyncResult(ApiModel):
    """What one sync did."""

    created: int  # new alerts turned into tasks
    resolved: int  # alerts Prism no longer reports
    error: str | None = None


class InfraAlertOut(ApiModel):
    """An alert and the task created for it."""

    id: int
    external_id: str
    title: str
    severity: AlertSeverity
    entity: str | None
    state: AlertState
    task_id: int | None
    assignee_name: str | None
    first_seen: datetime
    resolved_at: datetime | None


class RunbookOut(ApiModel):
    """A runbook someone can run from a task."""

    id: str
    name: str
    description: str
    variables: list[str]


class RunbookRequest(ApiModel):
    """Run a runbook from a task, with values for its inputs (e.g. {"vm_name": "web-01"})."""

    runbook_id: str = Field(min_length=1, max_length=100)
    variables: dict[str, str] = Field(default_factory=dict, max_length=20)


class RunbookRunOut(ApiModel):
    """The result, also posted as a comment on the task."""

    ok: bool
    summary: str
    run_id: str | None
