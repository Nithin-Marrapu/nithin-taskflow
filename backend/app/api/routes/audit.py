"""The audit log: who did what, and when. Admins only."""

from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, DbSession
from app.schemas.audit import AuditPage
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit", tags=["Audit log"])


@router.get("", response_model=AuditPage)
def list_audit_events(
    db: DbSession,
    _admin: AdminUser,
    actor_id: int | None = None,
    category: str | None = Query(None, description="auth, user, project, task, comment or nutanix"),
    search: str | None = Query(None, description="Words in the summary"),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> AuditPage:
    """Newest first, with filters. Also returns how many events each area has, for the filter chips."""
    service = AuditService(db)
    items, total = service.list_events(actor_id, category, search, date_from, date_to, limit, offset)
    return AuditPage(items=items, total=total, categories=service.category_counts())
