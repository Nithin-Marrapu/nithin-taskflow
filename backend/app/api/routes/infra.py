"""
Nutanix Prism Central integration endpoints.

    GET  /api/infra/status                   demo/live, last sync, counts          (admin)
    GET  /api/infra/health                   clusters, VM totals, open alerts      (admin)
    GET  /api/infra/alerts                   alerts and their tasks                (admin)
    POST /api/infra/sync                     pull alerts now                       (admin)
    POST /api/infra/demo/alert               demo mode: raise a realistic alert    (admin)
    POST /api/infra/alerts/{id}/resolve      mark an alert resolved                (admin)
    GET  /api/infra/runbooks                 runbooks that can be run              (logged in)
    POST /api/infra/tasks/{id}/runbook       run one from a task, result → comment (admin or assignee)
"""

from fastapi import APIRouter

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.schemas.infra import (
    InfraAlertOut,
    InfraHealthOut,
    InfraStatus,
    RunbookOut,
    RunbookRequest,
    RunbookRunOut,
    SyncResult,
)
from app.services.infra_service import InfraService

router = APIRouter(prefix="/infra", tags=["Nutanix integration"])


@router.get("/status", response_model=InfraStatus)
def status(db: DbSession, _admin: AdminUser):
    """Is Kairo connected to Prism Central (live) or using sample data (demo)?"""
    return InfraService(db).status()


@router.get("/health", response_model=InfraHealthOut)
def health(db: DbSession, _admin: AdminUser):
    """The cluster health card: clusters with AOS version, nodes and open alerts, plus VM totals."""
    return InfraService(db).health()


@router.get("/alerts", response_model=list[InfraAlertOut])
def alerts(db: DbSession, _admin: AdminUser):
    """Every alert seen, open first, with the task created for it."""
    return InfraService(db).list_alerts()


@router.post("/sync", response_model=SyncResult)
def sync(db: DbSession, _admin: AdminUser):
    """Pull open alerts from Prism Central now (new ones become assigned tasks)."""
    return InfraService(db).sync()


@router.post("/demo/alert", response_model=InfraAlertOut)
def simulate_alert(db: DbSession, _admin: AdminUser):
    """Demo mode: raise one realistic Nutanix alert, as if Prism just reported it."""
    return InfraService(db).simulate_alert()


@router.post("/alerts/{alert_id}/resolve", response_model=InfraAlertOut)
def resolve_alert(alert_id: int, db: DbSession, _admin: AdminUser):
    """Mark an alert resolved and note it on its task."""
    return InfraService(db).resolve_alert(alert_id)


@router.get("/runbooks", response_model=list[RunbookOut])
def runbooks(db: DbSession, _user: CurrentUser):
    """Self-Service runbooks that can be run from a task."""
    return [
        RunbookOut(id=r.id, name=r.name, description=r.description, variables=r.variables)
        for r in InfraService(db).list_runbooks()
    ]


@router.post("/tasks/{task_id}/runbook", response_model=RunbookRunOut)
def run_runbook(task_id: int, data: RunbookRequest, db: DbSession, user: CurrentUser):
    """Run a runbook from a task. Employees can only do this on their own tasks (others get 404)."""
    return InfraService(db).run_runbook(task_id, data.runbook_id, data.variables, actor=user)
