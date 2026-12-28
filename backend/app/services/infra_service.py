"""
Nutanix Prism Central → Kairo.

    sync()            pull open alerts; each new one becomes a task, assigned to the right person;
                      (real mode) alerts Prism no longer reports are marked resolved on their task
    simulate_alert()  demo mode: add one realistic new alert, as if Prism just raised it
    resolve_alert()   mark an alert resolved and say so on its task
    run_runbook()     run a Self-Service runbook from a task and post the result as a comment

Who gets an alert task: the least busy active employee whose job title fits the
alert (disk/host/CVM → Linux or Cloud, LCM/upgrades → Cloud, VMs → Automation...),
falling back to the least busy employee overall.
"""

import logging
import random
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.core.realtime import hub
from app.integrations.prism import DEMO_ALERT_POOL, PrismAlert, PrismError, get_prism
from app.integrations.teams import notify_alert
from app.models import (
    AlertSeverity,
    AlertState,
    InfraAlert,
    Project,
    Task,
    TaskActivity,
    TaskComment,
    TaskPriority,
    TaskStatus,
    User,
    UserRole,
)
from app.models.base import utcnow
from app.schemas.infra import (
    ClusterHealthOut,
    InfraAlertOut,
    InfraHealthOut,
    InfraStatus,
    RunbookRunOut,
    SyncResult,
)
from app.schemas.task import TaskCreate
from app.services.audit_service import record_event
from app.services.base import BaseService
from app.services.notification_service import active_admin_ids
from app.services.task_service import TaskService

logger = logging.getLogger("taskflow.infra")

PROJECT_NAME = "Nutanix Ops"
PROJECT_DESCRIPTION = "Tasks created automatically from Nutanix Prism Central alerts."

# Alert severity → task priority and how many days until it's due.
PRIORITY = {
    AlertSeverity.CRITICAL: TaskPriority.HIGH,
    AlertSeverity.WARNING: TaskPriority.MEDIUM,
    AlertSeverity.INFO: TaskPriority.LOW,
}
DUE_IN_DAYS = {AlertSeverity.CRITICAL: 0, AlertSeverity.WARNING: 2, AlertSeverity.INFO: 7}

# Words in the alert → job-title words of the people who should handle it (first match wins).
ROUTING = [
    (("lcm", "upgrade", "update", "firmware", "aos", "ahv"), ("cloud",)),
    (("disk", "storage", "container", "cvm", "host", "node", "replication", "protection"), ("linux", "cloud")),
    (("vm ", "vm'", "snapshot", "blueprint", "runbook"), ("automation", "cloud")),
]
DEFAULT_TEAM = ("cloud", "linux", "automation")


@dataclass
class _SyncState:
    """Remembered in memory between syncs (shown on the Nutanix Ops page)."""

    last_sync: object = None
    last_error: str | None = None


_state = _SyncState()

# Cluster and VM numbers change slowly: ask Prism at most once a minute (the dashboard reloads often).
HEALTH_CACHE_SECONDS = 60
_health_cache: dict = {"at": None, "clusters": [], "vms": None, "error": None}


class InfraService(BaseService):
    """Turn Prism Central alerts into tasks and run runbooks from tasks."""

    # ------------------------------- status --------------------------------
    def status(self) -> InfraStatus:
        """Demo or live, last sync, and alert counts."""
        settings = get_settings()
        counts = dict(self.db.execute(select(InfraAlert.state, func.count()).group_by(InfraAlert.state)).all())
        return InfraStatus(
            mode="demo" if settings.prism_demo_mode else "live",
            prism_url=None if settings.prism_demo_mode else settings.prism_url,
            last_sync=_state.last_sync,
            last_error=_state.last_error,
            open_alerts=counts.get(AlertState.OPEN, 0),
            resolved_alerts=counts.get(AlertState.RESOLVED, 0),
        )

    def list_alerts(self) -> list[InfraAlertOut]:
        """All alerts, open first, newest first."""
        alerts = self.db.scalars(
            select(InfraAlert).order_by(InfraAlert.state, InfraAlert.first_seen.desc(), InfraAlert.id.desc())
        )
        return [_alert_out(alert) for alert in alerts]

    # ------------------------------- health --------------------------------
    def health(self) -> InfraHealthOut:
        """
        The cluster health card: each cluster with its AOS version, node count and
        open alerts, plus VM totals. Prism is asked at most once a minute. If a part
        can't be read, the rest is still shown and `error` says what went wrong.
        """
        clusters, vms, error = _cached_prism_health()
        open_alerts = list(self.db.scalars(select(InfraAlert).where(InfraAlert.state == AlertState.OPEN)))

        cards = []
        for cluster in clusters:
            # An alert belongs to a cluster when its "affected" text names it (e.g. "Cluster NX-PROD").
            mine = [a for a in open_alerts if cluster.name.lower() in (a.entity or "").lower()]
            critical = sum(1 for a in mine if a.severity == AlertSeverity.CRITICAL)
            status = "critical" if critical else "warning" if mine else "healthy"
            cards.append(
                ClusterHealthOut(
                    name=cluster.name,
                    version=cluster.version,
                    nodes=cluster.nodes,
                    open_alerts=len(mine),
                    critical=critical,
                    status=status,
                )
            )
        return InfraHealthOut(
            mode="demo" if get_settings().prism_demo_mode else "live",
            clusters=cards,
            vms_total=vms.total if vms else None,
            vms_on=vms.powered_on if vms else None,
            open_alerts=len(open_alerts),
            critical_alerts=sum(1 for a in open_alerts if a.severity == AlertSeverity.CRITICAL),
            error=error,
            checked_at=_health_cache["at"] or utcnow(),
        )

    # -------------------------------- sync ---------------------------------
    def sync(self) -> SyncResult:
        """Pull open alerts from Prism; create tasks for new ones; (real mode) resolve the ones that cleared."""
        _state.last_sync = utcnow()
        try:
            alerts = get_prism().list_alerts()
        except PrismError as error:
            _state.last_error = str(error)
            logger.warning("Prism sync failed: %s", error)
            return SyncResult(created=0, resolved=0, error=str(error))
        _state.last_error = None

        known = set(self.db.scalars(select(InfraAlert.external_id)))
        created = sum(1 for alert in alerts if alert.external_id not in known and self._add(alert))

        resolved = 0
        if not get_settings().prism_demo_mode:  # demo alerts are only resolved by hand
            still_open = {alert.external_id for alert in alerts}
            gone = self.db.scalars(
                select(InfraAlert).where(InfraAlert.state == AlertState.OPEN, InfraAlert.external_id.not_in(still_open))
            )
            for alert in list(gone):
                self._resolve(alert, "✅ Prism Central no longer reports this alert: resolved.")
                resolved += 1
        return SyncResult(created=created, resolved=resolved)

    def simulate_alert(self) -> InfraAlertOut:
        """Demo mode only: raise one new realistic alert, as if Prism just reported it."""
        if not get_settings().prism_demo_mode:
            raise BusinessRuleError("Simulating alerts is only available in demo mode")
        used = set(self.db.scalars(select(InfraAlert.external_id)))
        fresh = [a for a in DEMO_ALERT_POOL if a.external_id not in used]
        template = random.choice(fresh or DEMO_ALERT_POOL)  # noqa: S311 (just picking a demo alert)
        # Re-using a template once the pool is used up: give it a new id so it's a new alert.
        suffix = "" if fresh else f"-{int(utcnow().timestamp())}"
        alert = PrismAlert(template.external_id + suffix, template.title, template.severity, template.entity)
        self._add(alert)
        return _alert_out(self.db.scalar(select(InfraAlert).where(InfraAlert.external_id == alert.external_id)))

    def resolve_alert(self, alert_id: int) -> InfraAlertOut:
        """Mark an alert resolved by hand (e.g. after fixing it) and note it on the task."""
        alert = self._get_or_404(InfraAlert, alert_id, "Alert")
        if alert.state == AlertState.OPEN:
            self._resolve(alert, "✅ Alert marked as resolved.")
        return _alert_out(alert)

    # ------------------------------ runbooks -------------------------------
    def list_runbooks(self):
        """Runbooks available to run from tasks."""
        try:
            return get_prism().list_runbooks()
        except PrismError as error:
            raise BusinessRuleError(str(error)) from error

    def run_runbook(self, task_id: int, runbook_id: str, variables: dict[str, str], actor: User) -> RunbookRunOut:
        """Run a runbook from a task (admins, or the task's assignee) and post the result as a comment."""
        task = TaskService(self.db).get(task_id, actor)  # 404 if the actor can't see the task
        runbooks = {r.id: r for r in self.list_runbooks()}
        runbook = runbooks.get(runbook_id)
        if runbook is None:
            raise NotFoundError(f"Runbook {runbook_id} not found")
        try:
            result = get_prism().run_runbook(runbook_id, variables)
        except PrismError as error:
            raise BusinessRuleError(str(error)) from error

        inputs = ", ".join(f"{k}={v}" for k, v in variables.items()) or "no inputs"
        icon = "▶️" if result.ok else "⚠️"
        self.db.add(
            TaskComment(
                task_id=task.id,
                author_id=actor.id,
                body=f"{icon} Ran runbook {runbook.name} ({inputs})\n{result.summary}",
            )
        )
        self.db.add(
            TaskActivity(
                task_id=task.id, actor_id=actor.id, action="runbook", message=f"{actor.full_name} ran {runbook.name}"
            )
        )
        outcome = "succeeded" if result.ok else "failed"
        record_event(
            self.db,
            actor,
            "nutanix.runbook_run",
            f"{actor.full_name} ran {runbook.name} ({inputs}): {outcome}",
            "task",
            task.id,
        )
        self.db.commit()
        hub.publish([*active_admin_ids(self.db), task.assignee_id or 0], {"type": "comment", "task_id": task.id})
        return RunbookRunOut(ok=result.ok, summary=result.summary, run_id=result.run_id)

    # ------------------------------- helpers -------------------------------
    def _add(self, alert: PrismAlert) -> bool:
        """Save a new alert and create its task (assigned, notified, live). Returns True when added."""
        severity = AlertSeverity(alert.severity)
        system = self._system_user()
        if system is None:
            logger.warning("No admin user yet: can't create alert tasks")
            return False
        assignee = self._pick_assignee(alert)
        description = (
            f"Created automatically from a Nutanix Prism Central alert.\n"
            f"Severity: {severity.value.upper()}\n"
            f"Affected: {alert.entity or 'unknown'}\n"
            f"Prism alert id: {alert.external_id}"
        )
        task = TaskService(self.db).create(
            self._project(system).id,
            TaskCreate(
                title=f"[{severity.value.upper()}] {alert.title}"[:200],
                description=description,
                priority=PRIORITY[severity],
                due_date=date.today() + timedelta(days=DUE_IN_DAYS[severity]),
                assignee_id=assignee.id if assignee else None,
            ),
            actor=system,
        )
        self.db.add(
            InfraAlert(
                external_id=alert.external_id,
                title=alert.title,
                severity=severity,
                entity=alert.entity,
                task_id=task.id,
            )
        )
        owner = assignee.full_name if assignee else "nobody (no employees yet)"
        where = alert.entity or "the cluster"
        summary = f'{severity.value.capitalize()} alert "{alert.title}" on {where} → assigned to {owner}'
        record_event(self.db, None, "nutanix.alert_received", summary, "task", task.id)
        self.db.commit()
        # Post it to the team's Teams channel too (if set up and severe enough; never blocks).
        notify_alert(severity.value, alert.title, alert.entity, assignee.full_name if assignee else None, task.id)
        return True

    def _resolve(self, alert: InfraAlert, message: str) -> None:
        """Mark resolved and leave a comment on the task (watchers see it live)."""
        alert.state = AlertState.RESOLVED
        alert.resolved_at = utcnow()
        record_event(self.db, None, "nutanix.alert_resolved", f'Alert resolved: "{alert.title}"', "task", alert.task_id)
        system = self._system_user()
        if alert.task_id and system:
            self.db.add(TaskComment(task_id=alert.task_id, author_id=system.id, body=message))
        self.db.commit()
        if alert.task_id:
            task = self.db.get(Task, alert.task_id)
            hub.publish(
                [*active_admin_ids(self.db), task.assignee_id if task else 0],
                {"type": "comment", "task_id": alert.task_id},
            )

    def _project(self, system: User) -> Project:
        """The "Nutanix Ops" project, created the first time it's needed."""
        project = self.db.scalar(select(Project).where(Project.name == PROJECT_NAME))
        if project is None:
            project = Project(name=PROJECT_NAME, description=PROJECT_DESCRIPTION, created_by_id=system.id)
            self.db.add(project)
            self.db.commit()
        return project

    def _system_user(self) -> User | None:
        """Alert tasks are created in the name of the first admin (shown as the creator)."""
        return self.db.scalar(
            select(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True)).order_by(User.id).limit(1)
        )

    def _pick_assignee(self, alert: PrismAlert) -> User | None:
        """Least busy active employee whose job title fits the alert; else least busy employee."""
        text = f"{alert.title} {alert.entity or ''} ".lower()
        wanted = next((titles for words, titles in ROUTING if any(w in text for w in words)), DEFAULT_TEAM)
        employees = list(self.db.scalars(select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True))))
        if not employees:
            return None
        fitting = [e for e in employees if any(w in (e.job_title or "").lower() for w in wanted)] or employees
        open_counts = dict(
            self.db.execute(
                select(Task.assignee_id, func.count())
                .where(Task.status != TaskStatus.COMPLETED, Task.assignee_id.is_not(None))
                .group_by(Task.assignee_id)
            ).all()
        )
        return min(fitting, key=lambda e: (open_counts.get(e.id, 0), e.full_name))


def _cached_prism_health():
    """(clusters, vm count, error) from Prism, re-read at most once a minute. Each part fails on its own."""
    now = utcnow()
    fresh = _health_cache["at"] and (now - _health_cache["at"]).total_seconds() < HEALTH_CACHE_SECONDS
    if not fresh:
        prism, problems = get_prism(), []
        try:
            _health_cache["clusters"] = prism.list_clusters()
        except PrismError as error:
            _health_cache["clusters"] = []
            problems.append(f"clusters: {error}")
        try:
            _health_cache["vms"] = prism.count_vms()
        except PrismError as error:
            _health_cache["vms"] = None
            problems.append(f"VMs: {error}")
        _health_cache.update(at=now, error="; ".join(problems) or None)
    return _health_cache["clusters"], _health_cache["vms"], _health_cache["error"]


def clear_health_cache() -> None:
    """Forget the cached Prism numbers (tests, or after changing settings)."""
    _health_cache.update(at=None, clusters=[], vms=None, error=None)


def _alert_out(alert: InfraAlert) -> InfraAlertOut:
    """Database row → API shape (with the assignee's name)."""
    assignee = alert.task.assignee.full_name if alert.task and alert.task.assignee else None
    return InfraAlertOut(
        id=alert.id,
        external_id=alert.external_id,
        title=alert.title,
        severity=alert.severity,
        entity=alert.entity,
        state=alert.state,
        task_id=alert.task_id,
        assignee_name=assignee,
        first_seen=alert.first_seen,
        resolved_at=alert.resolved_at,
    )


def run_scheduled_sync() -> None:
    """Used by the background loop in main.py: one sync with its own database session."""
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        result = InfraService(db).sync()
        if result.created or result.resolved:
            logger.info("Prism sync: %d new alert tasks, %d resolved", result.created, result.resolved)
