"""
Microsoft Teams integration endpoints (admin).

    GET  /api/teams/status   is a webhook set, when did the last message go out
    POST /api/teams/test     post a test card to the channel now
"""

from fastapi import APIRouter

from app.api.deps import AdminUser
from app.core.exceptions import BusinessRuleError
from app.integrations.teams import TeamsError, build_card, send_now, teams_status
from app.schemas.teams import TeamsStatus

router = APIRouter(prefix="/teams", tags=["Microsoft Teams"])


@router.get("/status", response_model=TeamsStatus)
def status(_admin: AdminUser):
    """Whether Teams messages are switched on (TEAMS_WEBHOOK_URL set) and how the last one went."""
    return teams_status()


@router.post("/test", response_model=TeamsStatus)
def send_test(admin: AdminUser):
    """Post a test card, so you can check the channel receives Kairo's messages."""
    card = build_card(
        title="✅ Kairo is connected",
        text=f"{admin.full_name} sent a test message. Nutanix alerts and morning briefs will appear here.",
        facts=[("From", "Kairo · The right task at the right time")],
    )
    try:
        send_now(card)
    except TeamsError as error:
        raise BusinessRuleError(str(error)) from error
    return teams_status()
