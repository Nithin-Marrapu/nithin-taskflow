"""Schemas for the Microsoft Teams integration."""

from datetime import datetime

from app.schemas.common import ApiModel


class TeamsStatus(ApiModel):
    """Shown on the Nutanix Ops page."""

    enabled: bool  # a webhook URL is set
    last_sent: datetime | None
    last_error: str | None
