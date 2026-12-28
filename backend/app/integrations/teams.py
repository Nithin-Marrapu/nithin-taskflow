"""
Posting messages to a Microsoft Teams channel.

Set TEAMS_WEBHOOK_URL in .env to a channel's webhook address. Both kinds work:
    - a classic "Incoming Webhook" connector URL, or
    - a Power Automate "Workflows" webhook ("Post to a channel when a webhook request is received").
Both accept the same message: an Adaptive Card, which Teams shows as a tidy card.

What Kairo posts:
    - Nutanix alerts at TEAMS_MIN_SEVERITY or worse, with who they were assigned to
    - the morning brief, when an admin clicks "Send to Teams"
    - a test message from the Nutanix Ops page

Sending happens in a background thread with a short timeout, so a slow or broken
webhook never slows down or breaks Kairo itself; failures are only logged.
"""

import json
import logging
import threading
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import get_settings

logger = logging.getLogger("taskflow.teams")

TIMEOUT_SECONDS = 8
SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}
SEVERITY_STYLE = {"critical": "Attention", "warning": "Warning", "info": "Accent"}  # Adaptive Card colours

# Remembered for the status shown on the Nutanix Ops page.
_last = {"sent_at": None, "error": None}


class TeamsError(Exception):
    """Teams refused the message or couldn't be reached."""


# ------------------------------ public helpers ------------------------------
def teams_enabled() -> bool:
    """True when a webhook URL is set."""
    return bool(get_settings().teams_webhook_url)


def teams_status() -> dict:
    """On/off, when the last message went out, and the last error (if any)."""
    return {"enabled": teams_enabled(), "last_sent": _last["sent_at"], "last_error": _last["error"]}


def notify_alert(severity: str, title: str, entity: str | None, assignee: str | None, task_id: int) -> None:
    """Post a Nutanix alert to the channel (in the background) if it is severe enough."""
    settings = get_settings()
    if not teams_enabled():
        return
    minimum = SEVERITY_ORDER.get(settings.teams_min_severity.lower(), 1)
    if SEVERITY_ORDER.get(severity, 1) < minimum:
        return
    icon = {"critical": "🔴", "warning": "🟠", "info": "🔵"}.get(severity, "🟠")
    card = build_card(
        title=f"{icon} {severity.upper()} Nutanix alert",
        text=title,
        facts=[("Affected", entity or "Cluster"), ("Assigned to", assignee or "Nobody yet")],
        style=SEVERITY_STYLE.get(severity, "Warning"),
        link=_task_link(task_id),
    )
    send_in_background(card)


def send_now(card: dict) -> None:
    """Send one card and wait for Teams' answer (used by the test button and the brief). Raises TeamsError."""
    url = get_settings().teams_webhook_url
    if not url:
        raise TeamsError("Teams is not set up: add TEAMS_WEBHOOK_URL to .env")
    request = Request(url, data=json.dumps(card).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (the admin's own webhook URL)
            response.read()
    except HTTPError as error:
        _last["error"] = f"Teams answered {error.code}"
        raise TeamsError(_last["error"]) from error
    except (URLError, TimeoutError, OSError) as error:
        _last["error"] = f"Can't reach Teams: {error}"
        raise TeamsError(_last["error"]) from error
    _last.update(sent_at=datetime.now().astimezone(), error=None)


def send_in_background(card: dict) -> None:
    """Send without making the caller wait; problems are logged, never raised."""
    _dispatch(card)


# --------------------------------- the card ---------------------------------
def build_card(
    title: str,
    text: str,
    facts: list[tuple[str, str]] | None = None,
    style: str = "Accent",
    link: str | None = None,
    sections: list[tuple[str, list[str]]] | None = None,
) -> dict:
    """
    An Adaptive Card message, the format Teams webhooks expect:
    a coloured title, a line of text, optional "label: value" facts,
    optional headed lists (the brief), and an "Open in Kairo" button.
    """
    body: list[dict] = [
        {"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium", "color": style, "wrap": True},
        {"type": "TextBlock", "text": text, "wrap": True},
    ]
    if facts:
        body.append({"type": "FactSet", "facts": [{"title": label, "value": value} for label, value in facts]})
    for heading, lines in sections or []:
        body.append({"type": "TextBlock", "text": heading, "weight": "Bolder", "spacing": "Medium", "wrap": True})
        body.append({"type": "TextBlock", "text": "\n".join(f"- {line}" for line in lines) or "-", "wrap": True})
    content: dict = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "body": body,
    }
    if link:
        content["actions"] = [{"type": "Action.OpenUrl", "title": "Open in Kairo", "url": link}]
    return {
        "type": "message",
        "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "content": content}],
    }


# --------------------------------- helpers ----------------------------------
def _task_link(task_id: int) -> str | None:
    """Link to Kairo's task list, when PUBLIC_URL is set (Teams needs a full address)."""
    base = get_settings().public_url.rstrip("/")
    return f"{base}/admin/tasks?task={task_id}" if base else None


def _deliver(card: dict) -> None:
    """Runs in the background thread."""
    try:
        send_now(card)
    except TeamsError as error:
        logger.warning("Teams message not sent: %s", error)


def _dispatch(card: dict) -> None:
    """Start the background send (tests replace this to capture cards instead)."""
    threading.Thread(target=_deliver, args=(card,), daemon=True).start()
