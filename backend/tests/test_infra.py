"""Nutanix Prism Central integration: alerts → assigned tasks, resolving, runbooks, demo and real mode."""

import pytest

from app.integrations import prism
from app.models import User
from app.services import infra_service
from tests.conftest import login


@pytest.fixture
def team(db, make_user) -> dict[str, User]:
    """An infra team with job titles, so alerts can be routed to the right person."""
    people = {
        "cloud": make_user("Karthik Rao"),
        "linux": make_user("Rahul Menon"),
        "automation": make_user("Ananya Gupta"),
    }
    people["cloud"].job_title = "Cloud Engineer"
    people["linux"].job_title = "Linux Administrator"
    people["automation"].job_title = "Automation Engineer"
    db.commit()
    return people


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    """Every test starts in demo mode with a clean sync status."""
    settings = infra_service.get_settings()
    monkeypatch.setattr(settings, "prism_url", "")
    monkeypatch.setattr(infra_service, "_state", infra_service._SyncState())


def tasks_by_title(client, headers) -> dict[str, dict]:
    """All tasks the caller can see, keyed by title."""
    return {t["title"]: t for t in client.get("/api/tasks?limit=200", headers=headers).json()["items"]}


def test_demo_sync_turns_alerts_into_routed_tasks_once(client, admin_headers, admin, team):
    """Each alert becomes one task in 'Nutanix Ops', priority from severity, routed by job title."""
    first = client.post("/api/infra/sync", headers=admin_headers).json()
    assert first == {"created": 4, "resolved": 0, "error": None}
    assert client.post("/api/infra/sync", headers=admin_headers).json()["created"] == 0  # no duplicates

    tasks = tasks_by_title(client, admin_headers)
    disk = tasks["[CRITICAL] Storage container 'default' is 92% full"]
    assert disk["project_name"] == "Nutanix Ops"
    assert disk["priority"] == "high"
    assert disk["assignee"]["full_name"] in {"Rahul Menon", "Karthik Rao"}  # storage → Linux / Cloud
    lcm = tasks["[WARNING] LCM: AOS 6.10.1 update available"]
    assert lcm["assignee"]["full_name"] == "Karthik Rao" and lcm["priority"] == "medium"  # upgrades → Cloud

    status = client.get("/api/infra/status", headers=admin_headers).json()
    assert status["mode"] == "demo" and status["open_alerts"] == 4 and status["last_sync"]


def test_simulated_alert_notifies_the_assignee_and_is_admin_only(client, admin_headers, team):
    alert = client.post("/api/infra/demo/alert", headers=admin_headers).json()
    assert alert["state"] == "open" and alert["task_id"] and alert["assignee_name"]

    assignee = next(u for u in team.values() if u.full_name == alert["assignee_name"])
    bell = client.get("/api/notifications", headers=login(client, assignee)).json()
    # Opening the bell can also add a "due soon" reminder (critical = due today), so check the set.
    assert "assigned" in {item["kind"] for item in bell["items"]}

    employee_headers = login(client, team["cloud"])
    assert client.post("/api/infra/demo/alert", headers=employee_headers).status_code == 403
    assert client.post("/api/infra/sync", headers=employee_headers).status_code == 403


def test_resolving_an_alert_comments_on_its_task(client, admin_headers, team):
    alert = client.post("/api/infra/demo/alert", headers=admin_headers).json()
    resolved = client.post(f"/api/infra/alerts/{alert['id']}/resolve", headers=admin_headers).json()
    assert resolved["state"] == "resolved" and resolved["resolved_at"]
    comments = client.get(f"/api/tasks/{alert['task_id']}/comments", headers=admin_headers).json()
    assert comments[-1]["body"].startswith("✅ Alert marked as resolved")


def test_run_runbook_from_a_task(client, admin_headers, team):
    """The assignee runs NM_ListandCheck_VM; the result lands as a comment. Others can't."""
    client.post("/api/infra/sync", headers=admin_headers)
    task = tasks_by_title(client, admin_headers)["[WARNING] VM 'db-01' memory usage above 90% for 30 minutes"]
    owner = next(u for u in team.values() if u.full_name == task["assignee"]["full_name"])
    owner_headers = login(client, owner)

    runbooks = {r["name"]: r for r in client.get("/api/infra/runbooks", headers=owner_headers).json()}
    check_vm = runbooks["NM_ListandCheck_VM"]
    assert check_vm["variables"] == ["vm_name"]

    url = f"/api/infra/tasks/{task['id']}/runbook"
    found = client.post(
        url, json={"runbook_id": check_vm["id"], "variables": {"vm_name": "db-01"}}, headers=owner_headers
    )
    assert found.json()["ok"] is True and "SUCCESS" in found.json()["summary"]
    missing = client.post(
        url, json={"runbook_id": check_vm["id"], "variables": {"vm_name": "ghost"}}, headers=owner_headers
    )
    assert missing.json()["ok"] is False

    comments = client.get(f"/api/tasks/{task['id']}/comments", headers=owner_headers).json()
    assert comments[-2]["body"].startswith("▶️ Ran runbook NM_ListandCheck_VM (vm_name=db-01)")

    stranger = next(u for u in team.values() if u.id != owner.id)
    body = {"runbook_id": check_vm["id"], "variables": {"vm_name": "db-01"}}
    assert client.post(url, json=body, headers=login(client, stranger)).status_code == 404
    assert client.post(url, json={"runbook_id": "nope"}, headers=owner_headers).status_code == 404


def test_live_mode_reads_prism_v4_alerts_and_resolves_cleared_ones(client, admin_headers, team, monkeypatch):
    """Real mode: Prism's JSON is parsed, and an alert that disappears is resolved on its task."""
    monkeypatch.setattr(infra_service.get_settings(), "prism_url", "https://172.16.0.252:9440")
    alerts_now = [
        {
            "extId": "a1",
            "title": "CVM 10.0.1.12 is unreachable",
            "severity": "CRITICAL",
            "isResolved": False,
            "sourceEntity": {"name": "NX-03", "type": "host"},
        },
        {"extId": "a2", "title": "Old alert", "severity": "INFO", "isResolved": True},
    ]
    monkeypatch.setattr(prism.PrismClient, "_request", lambda self, method, path, body=None: {"data": alerts_now})

    assert client.post("/api/infra/sync", headers=admin_headers).json() == {"created": 1, "resolved": 0, "error": None}
    alert = client.get("/api/infra/alerts", headers=admin_headers).json()[0]
    assert alert["entity"] == "Host NX-03" and alert["severity"] == "critical"

    alerts_now.clear()  # Prism no longer reports it
    assert client.post("/api/infra/sync", headers=admin_headers).json()["resolved"] == 1
    comments = client.get(f"/api/tasks/{alert['task_id']}/comments", headers=admin_headers).json()
    assert "no longer reports this alert" in comments[-1]["body"]


def test_live_mode_problems_are_reported_not_crashing(client, admin_headers, monkeypatch):
    monkeypatch.setattr(infra_service.get_settings(), "prism_url", "https://172.16.0.252:9440")

    def unreachable(self, method, path, body=None):
        raise prism.PrismError("Can't reach Prism Central at https://172.16.0.252:9440")

    monkeypatch.setattr(prism.PrismClient, "_request", unreachable)
    result = client.post("/api/infra/sync", headers=admin_headers).json()
    assert result["created"] == 0 and "Can't reach" in result["error"]
    status = client.get("/api/infra/status", headers=admin_headers).json()
    assert status["mode"] == "live" and "Can't reach" in status["last_error"]


def test_live_runbook_waits_for_the_result(client, admin_headers, team, monkeypatch):
    """Real mode runbook: list → execute → poll the runlog until SUCCESS."""
    monkeypatch.setattr(infra_service.get_settings(), "prism_url", "https://pc:9440")
    monkeypatch.setattr(prism.time, "sleep", lambda seconds: None)
    states = iter(["RUNNING", "SUCCESS"])

    def fake_prism(self, method, path, body=None):
        if path.endswith("/runbooks/list"):
            entity = {
                "metadata": {"uuid": "rb-1"},
                "status": {
                    "name": "NM_ListandCheck_VM",
                    "resources": {"runbook": {"variable_list": [{"name": "vm_name"}]}},
                },
            }
            return {"entities": [entity]}
        if path.endswith("/execute"):
            assert body == {"spec": {"args": [{"name": "vm_name", "value": "web-01"}]}}
            return {"status": {"runlog_uuid": "run-9"}}
        if "/runlogs/" in path:
            return {"status": {"state": next(states)}}
        return {"data": []}

    monkeypatch.setattr(prism.PrismClient, "_request", fake_prism)
    project = client.post("/api/projects", json={"name": "Ops"}, headers=admin_headers).json()
    task = client.post(
        f"/api/projects/{project['id']}/tasks", json={"title": "Check web-01"}, headers=admin_headers
    ).json()
    body = {"runbook_id": "rb-1", "variables": {"vm_name": "web-01"}}
    result = client.post(f"/api/infra/tasks/{task['id']}/runbook", json=body, headers=admin_headers).json()
    assert result == {"ok": True, "summary": "Finished in Prism Central: SUCCESS.", "run_id": "run-9"}


def test_assistant_answers_cluster_questions(client, admin_headers, team):
    client.post("/api/infra/sync", headers=admin_headers)
    answer = client.post(
        "/api/assistant/chat",
        json={"messages": [{"role": "user", "content": "Any cluster issues today?"}]},
        headers=admin_headers,
    ).json()
    assert answer["reply"].startswith("4 open Nutanix alerts (1 critical)")
    assert len(answer["tasks"]) == 4
