"""
The morning brief.

    GET  /api/brief         today's brief: team view for admins, personal for employees
    POST /api/brief/teams   post the team brief to the Teams channel (admin)
"""

from fastapi import APIRouter

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.core.exceptions import BusinessRuleError
from app.integrations.teams import TeamsError, build_card, send_now
from app.schemas.brief import BriefOut, BriefShareResult
from app.services.brief_service import BriefService

router = APIRouter(prefix="/brief", tags=["Morning brief"])


@router.get("", response_model=BriefOut)
def get_brief(db: DbSession, user: CurrentUser):
    """Today's standup summary for the person asking."""
    return BriefService(db).brief(user)


@router.post("/teams", response_model=BriefShareResult)
def share_to_teams(db: DbSession, admin: AdminUser):
    """Send today's team brief to the Teams channel as a card."""
    brief = BriefService(db).brief(admin)
    card = build_card(
        title=f"☀️ Morning brief · {brief.generated_at.astimezone().strftime('%a %d %b')}",
        text=brief.headline,
        sections=[(f"{s.icon} {s.title}", [item.text for item in s.items]) for s in brief.sections],
        facts=[("Sent by", admin.full_name)],
    )
    try:
        send_now(card)
    except TeamsError as error:
        raise BusinessRuleError(str(error)) from error
    return BriefShareResult(sent=True, message="Sent to Teams.")
