"""
Talking to Nutanix Prism Central.

Two classes with the same three methods, so the rest of the app doesn't care which one it gets:

    list_alerts()                 → open alerts            (Prism v4 monitoring API)
    list_runbooks()               → runbooks you can run   (Self-Service / Calm v3 API)
    run_runbook(id, variables)    → start one, wait briefly for the result

    PrismClient  the real thing, used when PRISM_URL is set in .env
    DemoPrism    realistic sample data, used when PRISM_URL is empty (demo mode)

`get_prism()` returns the right one.

Notes for real mode (check these against your Prism Central version):
    - Alerts:   GET  /api/monitoring/v4.0/serviceability/alerts   (path configurable: PRISM_ALERTS_PATH)
    - Runbooks: POST /api/nutanix/v3/runbooks/list
                POST /api/nutanix/v3/runbooks/{uuid}/execute
                GET  /api/nutanix/v3/runbooks/runlogs/{runlog_uuid}   (to see if it finished)
    - Login is HTTP Basic auth with a service account; Prism's certificate is usually
      self-signed, so certificate checks are off unless PRISM_VERIFY_SSL=true.
"""

import base64
import json
import ssl
import time
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from app.core.config import get_settings


class PrismError(Exception):
    """Prism Central couldn't be reached or answered with an error."""


@dataclass
class PrismAlert:
    """One alert, in the simple shape the rest of Kairo uses."""

    external_id: str  # Prism's id (extId)
    title: str
    severity: str  # "critical" | "warning" | "info"
    entity: str | None = None  # what it's about: "Cluster NX-PROD", "VM db-01"...


@dataclass
class Runbook:
    """A Self-Service runbook and the inputs it asks for."""

    id: str
    name: str
    description: str = ""
    variables: list[str] = field(default_factory=list)


@dataclass
class RunbookResult:
    """What happened when a runbook ran."""

    ok: bool
    summary: str  # one or two lines for the task comment
    run_id: str | None = None


# ---------------------------------------------------------------------------
# Real Prism Central
# ---------------------------------------------------------------------------
class PrismClient:
    """Calls Prism Central's REST APIs with a service account."""

    # Wait at most this long for a runbook to finish before reporting "still running".
    RUN_WAIT_SECONDS = 25
    FINISHED_STATES = {"SUCCESS", "FAILURE", "ERROR", "ABORTED", "TIMEOUT"}

    def __init__(self) -> None:
        """Read the connection settings once."""
        settings = get_settings()
        self.base_url = settings.prism_url.rstrip("/")
        self.alerts_path = settings.prism_alerts_path
        self.timeout = settings.prism_timeout_seconds
        token = base64.b64encode(f"{settings.prism_username}:{settings.prism_password}".encode()).decode()
        self.headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self.ssl_context = None if settings.prism_verify_ssl else ssl._create_unverified_context()  # noqa: S323

    # ------------------------------- alerts --------------------------------
    def list_alerts(self) -> list[PrismAlert]:
        """Open (unresolved) alerts, newest first."""
        query = urlencode({"$limit": 100, "$filter": "isResolved eq false"}, quote_via=quote)
        body = self._request("GET", f"{self.alerts_path}?{query}")
        alerts = []
        for item in body.get("data") or []:
            if item.get("isResolved"):
                continue  # in case the filter wasn't applied by this PC version
            alerts.append(
                PrismAlert(
                    external_id=str(item.get("extId") or item.get("id")),
                    title=(item.get("title") or item.get("message") or item.get("alertType") or "Prism alert")[:255],
                    severity=_severity(item.get("severity")),
                    entity=_entity_name(item),
                )
            )
        return alerts

    # ------------------------------ runbooks -------------------------------
    def list_runbooks(self) -> list[Runbook]:
        """Runbooks defined in Self-Service, with the names of their input variables."""
        body = self._request("POST", "/api/nutanix/v3/runbooks/list", {"kind": "runbook", "length": 100})
        runbooks = []
        for entity in body.get("entities") or []:
            status = entity.get("status") or {}
            resources = (status.get("resources") or {}).get("runbook") or {}
            runbooks.append(
                Runbook(
                    id=entity.get("metadata", {}).get("uuid", ""),
                    name=status.get("name") or "Runbook",
                    description=status.get("description") or "",
                    variables=[v.get("name") for v in resources.get("variable_list") or [] if v.get("name")],
                )
            )
        return runbooks

    def run_runbook(self, runbook_id: str, variables: dict[str, str]) -> RunbookResult:
        """Start a runbook, then check on it for a short while to report how it ended."""
        args = [{"name": name, "value": value} for name, value in variables.items()]
        started = self._request("POST", f"/api/nutanix/v3/runbooks/{runbook_id}/execute", {"spec": {"args": args}})
        run_id = (started.get("status") or {}).get("runlog_uuid")
        if not run_id:
            return RunbookResult(ok=False, summary="Prism didn't return a run id, so the run couldn't be tracked.")

        deadline = time.monotonic() + self.RUN_WAIT_SECONDS
        state = "RUNNING"
        while time.monotonic() < deadline:
            run = self._request("GET", f"/api/nutanix/v3/runbooks/runlogs/{run_id}")
            state = ((run.get("status") or {}).get("state") or "RUNNING").upper()
            if state in self.FINISHED_STATES:
                break
            time.sleep(2)

        if state not in self.FINISHED_STATES:
            return RunbookResult(
                ok=True, summary="Started; still running. Check Prism Central for the result.", run_id=run_id
            )
        return RunbookResult(ok=state == "SUCCESS", summary=f"Finished in Prism Central: {state}.", run_id=run_id)

    # ------------------------------- helper --------------------------------
    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        """Send one request to Prism Central and return the JSON answer (raises PrismError on problems)."""
        data = json.dumps(body).encode() if body is not None else None
        request = Request(f"{self.base_url}{path}", data=data, headers=self.headers, method=method)
        try:
            with urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:  # noqa: S310
                raw = response.read()
                return json.loads(raw) if raw else {}
        except HTTPError as error:
            raise PrismError(f"Prism Central answered {error.code} for {path}") from error
        except (URLError, TimeoutError, OSError) as error:
            raise PrismError(f"Can't reach Prism Central at {self.base_url}: {error}") from error


def _severity(value) -> str:
    """Prism's CRITICAL / WARNING / INFO (any case) → ours."""
    text = str(value or "").lower()
    return text if text in {"critical", "warning", "info"} else "warning"


def _entity_name(item: dict) -> str | None:
    """The name of what the alert is about, from whichever field this PC version uses."""
    source = item.get("sourceEntity") or {}
    if source.get("name"):
        return f"{(source.get('type') or '').title()} {source['name']}".strip()[:150]
    affected = item.get("affectedEntities") or []
    if affected and affected[0].get("name"):
        return str(affected[0]["name"])[:150]
    return None


# ---------------------------------------------------------------------------
# Demo mode
# ---------------------------------------------------------------------------
# Alerts a fresh demo starts with.
DEMO_ALERTS = [
    PrismAlert("demo-disk-default", "Storage container 'default' is 92% full", "critical", "Cluster NX-PROD"),
    PrismAlert("demo-lcm-aos", "LCM: AOS 6.10.1 update available", "warning", "Cluster NX-PROD"),
    PrismAlert("demo-vm-db01-mem", "VM 'db-01' memory usage above 90% for 30 minutes", "warning", "VM db-01"),
    PrismAlert("demo-ncc-check", "NCC health check finished with 2 warnings", "info", "Cluster NX-PROD"),
]

# Alerts the "Simulate alert" button picks from, one at a time.
DEMO_ALERT_POOL = [
    PrismAlert("demo-cvm-unreachable", "CVM 10.0.1.12 is unreachable", "critical", "Host NX-03"),
    PrismAlert("demo-disk-failure", "Disk failure detected on node NX-01 (slot 3)", "critical", "Host NX-01"),
    PrismAlert("demo-host-cpu", "Host NX-02 CPU usage above 95%", "warning", "Host NX-02"),
    PrismAlert("demo-replication", "Protection domain 'PD-Prod' replication failed", "critical", "Cluster NX-PROD"),
    PrismAlert("demo-vm-off", "VM 'app-02' powered off unexpectedly", "warning", "VM app-02"),
    PrismAlert("demo-old-snapshot", "Snapshot of VM 'web-01' is older than 30 days", "info", "VM web-01"),
]

DEMO_RUNBOOKS = [
    Runbook("demo-rb-check-vm", "NM_ListandCheck_VM", "List all VMs and check if a VM is present", ["vm_name"]),
    Runbook("demo-rb-snapshots", "Clean up old snapshots", "Delete snapshots older than N days", ["older_than_days"]),
    Runbook("demo-rb-cvm", "Restart CVM services", "Restart Genesis on a host's CVM", ["host"]),
    Runbook("demo-rb-logs", "Collect log bundle", "Create a Logbay bundle for support", ["cluster"]),
]

# A small pretend VM inventory for NM_ListandCheck_VM.
DEMO_VMS = {"web-01": "ON", "web-02": "ON", "db-01": "ON", "app-02": "OFF", "jump-01": "ON", "backup-01": "ON"}


class DemoPrism:
    """Same methods as PrismClient, answered from the sample data above."""

    def list_alerts(self) -> list[PrismAlert]:
        """The starting demo alerts (new ones come from the Simulate button)."""
        return list(DEMO_ALERTS)

    def list_runbooks(self) -> list[Runbook]:
        """The demo runbooks, including the NM_ListandCheck_VM runbook built in NCM Self-Service."""
        return list(DEMO_RUNBOOKS)

    def run_runbook(self, runbook_id: str, variables: dict[str, str]) -> RunbookResult:
        """Pretend to run a runbook and return a believable result."""
        runbook = next((r for r in DEMO_RUNBOOKS if r.id == runbook_id), None)
        if runbook is None:
            return RunbookResult(ok=False, summary=f"Runbook {runbook_id} not found.")
        run_id = f"demo-run-{int(time.time())}"
        if runbook.name == "NM_ListandCheck_VM":
            vm = (variables.get("vm_name") or "").strip()
            if vm in DEMO_VMS:
                return RunbookResult(True, f"SUCCESS: VM '{vm}' found (power state {DEMO_VMS[vm]}).", run_id)
            return RunbookResult(False, f"NOT FOUND: no VM named '{vm}' (checked {len(DEMO_VMS)} VMs).", run_id)
        if runbook.name == "Clean up old snapshots":
            days = variables.get("older_than_days") or "7"
            return RunbookResult(True, f"SUCCESS: deleted 6 snapshots older than {days} days, freed 182 GB.", run_id)
        if runbook.name == "Restart CVM services":
            host = variables.get("host") or "NX-02"
            return RunbookResult(True, f"SUCCESS: Genesis restarted on the CVM of {host}; all services UP.", run_id)
        cluster = variables.get("cluster") or "NX-PROD"
        return RunbookResult(True, f"SUCCESS: log bundle for {cluster} created (logbay bundle, 312 MB).", run_id)


def get_prism() -> PrismClient | DemoPrism:
    """The real client when PRISM_URL is set, otherwise demo mode."""
    return DemoPrism() if get_settings().prism_demo_mode else PrismClient()
