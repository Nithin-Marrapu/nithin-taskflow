"""
The five features added for the review:
audit log, smart assignee suggestions, morning brief, cluster health card, Teams alerts.
"""

from datetime import date, timedelta

import pytest

from app.integrations import prism, teams
from app.models import Task, TaskStatus, User
from app.services import brief_service, infra_service
from tests.conftest import login


# --------------------------------- fixtures ---------------------------------
@pytest.fixture(autouse=True)
def clean_integrations(monkeypatch):
    """Every test: demo mode, no Teams, no Ollama, empty caches."""
    settings = infra_service.get_settings()
    monkeypatch.setattr(settings, "prism_url", "")
    monkeypatch.setattr(settings, "teams_webhook_url", "")
    monkeypatch.setattr(settings, "teams_min_severity", "warning")
    monkeypatch.setattr(settings, "ollama_url", "")
    monkeypatch.setattr(infra_service, "_state", infra_service._SyncState())
    infra_service.clear_health_cache()
    yield
    infra_service.clear_health_cache()


@pytest.fixture
def team(db, make_user) -> dict[str, User]:
    """Three engineers with job titles."""
    people = {
        "linux": make_user("Rahul Menon"),
        "cloud": make_user("Karthik Rao"),
        "dev": make_user("Divya Nair"),
    }
    people["linux"].job_title = "Linux Administrator"
    people["cloud"].job_title = "Cloud Engineer"
    people["dev"].job_title = "Frontend Developer"
    db.commit()
    return people


@pytest.fixture
def sent_cards(monkeypatch) -> list[dict]:
    """Capture Teams cards instead of starting a background thread."""
    cards: list[dict] = []
    monkeypatch.setattr(teams, "_dispatch", cards.append)
    return cards


def finish(client, headers, task_id: int) -> None:
    """Mark a task completed."""
    response = client.patch(f"/api/tasks/{task_id}", json={"status": "completed"}, headers=headers)
    assert response.status_code == 200, response.text


# -------------------------------- audit log ---------------------------------
def test_audit_log_records_who_did_what_and_filters(client, admin, admin_headers, employee, project, make_task):
    task = make_task(project["id"], title="Patch hosts", assignee_id=employee.id)
    employee_headers = login(client, employee)
    client.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}, headers=employee_headers)
    client.post(f"/api/tasks/{task['id']}/comments", json={"body": "On it @admin"}, headers=employee_headers)

    page = client.get("/api/audit?limit=100", headers=admin_headers).json()
    actions = [e["action"] for e in page["items"]]
    assert actions[0] == "comment.added"  # newest first
    for expected in ("auth.login", "project.created", "task.created", "task.assigned", "task.status_changed"):
        assert expected in actions
    moved = next(e for e in page["items"] if e["action"] == "task.status_changed")
    assert moved["actor_name"] == "Ravi Kumar" and '"Patch hosts"' in moved["summary"]
    assert moved["target_type"] == "task" and moved["target_id"] == task["id"]
    assert page["categories"]["task"] >= 3

    only_tasks = client.get("/api/audit?category=task", headers=admin_headers).json()
    assert only_tasks["items"] and {e["category"] for e in only_tasks["items"]} == {"task"}
    by_ravi = client.get(f"/api/audit?actor_id={employee.id}", headers=admin_headers).json()
    assert {e["actor_name"] for e in by_ravi["items"]} == {"Ravi Kumar"}
    searched = client.get("/api/audit?search=commented", headers=admin_headers).json()
    assert searched["total"] == 1 and "mentioned Admin" in searched["items"][0]["summary"]
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    assert client.get(f"/api/audit?date_from={tomorrow}", headers=admin_headers).json()["total"] == 0


def test_failed_logins_are_logged_and_the_log_is_admin_only(client, admin_headers, employee, employee_headers):
    response = client.post("/api/auth/login", data={"username": "nobody@company.com", "password": "wrong"})
    assert response.status_code == 401
    failed = client.get("/api/audit?category=auth&search=failed", headers=admin_headers).json()["items"]
    assert failed[0]["actor_name"] == "nobody@company.com" and failed[0]["actor_id"] is None
    assert client.get("/api/audit", headers=employee_headers).status_code == 403


def test_people_and_nutanix_events_are_logged(client, admin, admin_headers, team):
    client.patch(f"/api/users/{team['dev'].id}", json={"is_active": False}, headers=admin_headers)
    client.post("/api/infra/sync", headers=admin_headers)
    events = client.get("/api/audit?limit=200", headers=admin_headers).json()["items"]
    assert any(e["action"] == "user.deactivated" and "Divya Nair" in e["summary"] for e in events)
    received = [e for e in events if e["action"] == "nutanix.alert_received"]
    assert len(received) == 4 and received[0]["actor_name"] == "Prism Central"
    assert "→ assigned to" in received[0]["summary"]


# --------------------------- assignee suggestions ---------------------------
def test_suggestions_prefer_similar_work_and_matching_job_title(client, admin_headers, team, project, make_task):
    for title in ("Patch Linux servers", "Harden SSH on servers", "Patch kernel on db hosts"):
        task = make_task(project["id"], title=title, assignee_id=team["linux"].id)
        finish(client, admin_headers, task["id"])
    make_task(project["id"], title="Build login screen", assignee_id=team["dev"].id)

    suggestions = client.get(
        "/api/users/suggest-assignee",
        params={"title": "Patch servers in DC2", "project_id": project["id"]},
        headers=admin_headers,
    ).json()
    best = suggestions[0]
    assert best["full_name"] == "Rahul Menon" and best["best"] is True
    assert "3 similar tasks done" in best["reasons"]  # each title shares "patch" or "server"
    assert "Job title fits (Linux Administrator)" in best["reasons"]
    assert len(suggestions) == 3 and suggestions[1]["best"] is False


def test_suggestions_avoid_overloaded_people(client, admin_headers, db, make_user, project, make_task):
    busy, free = make_user("Busy Bee"), make_user("Free Bird")
    busy.job_title = free.job_title = "Cloud Engineer"
    db.commit()
    for n in range(5):
        make_task(project["id"], title=f"Ticket {n}", assignee_id=busy.id)
    result = client.get("/api/users/suggest-assignee?title=Upgrade AOS on NX-PROD", headers=admin_headers).json()
    assert [s["full_name"] for s in result[:2]] == ["Free Bird", "Busy Bee"]
    assert "No open tasks" in result[0]["reasons"] and "5 open tasks" in result[1]["reasons"]


def test_suggestions_are_admin_only(client, employee_headers):
    assert client.get("/api/users/suggest-assignee?title=Anything", headers=employee_headers).status_code == 403


# ------------------------------- morning brief ------------------------------
def test_admin_brief_covers_alerts_overdue_today_done_and_load(client, admin_headers, db, team, project, make_task):
    late = make_task(project["id"], title="Renew certificates", assignee_id=team["linux"].id)
    db.get(Task, late["id"]).due_date = date.today() - timedelta(days=3)  # the API refuses past due dates
    db.commit()
    make_task(project["id"], title="Ship release notes", assignee_id=team["dev"].id, due_date=date.today().isoformat())
    done = make_task(project["id"], title="Rotate passwords", assignee_id=team["cloud"].id)
    finish(client, admin_headers, done["id"])
    client.post("/api/infra/sync", headers=admin_headers)

    brief = client.get("/api/brief", headers=admin_headers).json()
    assert brief["scope"] == "team" and brief["source"] == "rules"
    assert brief["greeting"] == "Good morning, Admin."
    sections = {s["title"]: s for s in brief["sections"]}
    assert "1 critical alert" in brief["headline"] and "1 overdue task" in brief["headline"]
    assert any("Storage container" in i["text"] and i["task_id"] for i in sections["Nutanix"]["items"])
    assert "Renew certificates · Rahul Menon · 3 days late" in sections["Overdue"]["items"][0]["text"]
    due_today = [i["text"] for i in sections["Due today"]["items"]]
    assert due_today[0].startswith("[CRITICAL]")  # high priority first (critical alerts are due today)
    assert "Ship release notes · Divya Nair" in due_today
    assert "1 task completed (Karthik Rao 1)" in sections["Done in the last 24 hours"]["items"][0]["text"]
    assert "Team load" in sections
    assert brief["text"].startswith("Kairo morning brief") and "⏰ Overdue" in brief["text"]


def test_employee_brief_is_personal(client, admin_headers, employee, other_employee, project, make_task):
    make_task(project["id"], title="My urgent fix", assignee_id=employee.id, priority="high")
    make_task(project["id"], title="Priya's private task", assignee_id=other_employee.id)
    brief = client.get("/api/brief", headers=login(client, employee)).json()
    assert brief["scope"] == "personal" and "1 open task" in brief["headline"]
    assert "My urgent fix" in brief["text"] and "Priya" not in brief["text"]
    assert brief["sections"][-1]["title"] == "Start next"


def test_brief_uses_ollama_for_the_opening_only_when_sensible(client, admin_headers, monkeypatch):
    monkeypatch.setattr(infra_service.get_settings(), "ollama_url", "http://ollama")
    monkeypatch.setattr(brief_service, "_ask_ollama", lambda prompt, as_json: "A calm day: nothing urgent.")
    brief = client.get("/api/brief", headers=admin_headers).json()
    assert brief["headline"] == "A calm day: nothing urgent." and brief["source"] == "ollama"
    monkeypatch.setattr(brief_service, "_ask_ollama", lambda prompt, as_json: "x" * 900)  # rambling → ignored
    assert client.get("/api/brief", headers=admin_headers).json()["source"] == "rules"


def test_brief_can_be_sent_to_teams(client, admin_headers, monkeypatch):
    assert client.post("/api/brief/teams", headers=admin_headers).status_code == 422  # no webhook yet
    posted = []
    monkeypatch.setattr(infra_service.get_settings(), "teams_webhook_url", "https://teams.example/webhook")
    monkeypatch.setattr("app.api.routes.brief.send_now", posted.append)
    assert client.post("/api/brief/teams", headers=admin_headers).json() == {"sent": True, "message": "Sent to Teams."}
    content = posted[0]["attachments"][0]["content"]
    assert content["type"] == "AdaptiveCard" and content["body"][0]["text"].startswith("☀️ Morning brief")


# ---------------------------- cluster health card ---------------------------
def test_cluster_health_in_demo_mode_links_alerts_to_clusters(client, admin_headers, team):
    client.post("/api/infra/sync", headers=admin_headers)
    health = client.get("/api/infra/health", headers=admin_headers).json()
    assert health["mode"] == "demo" and health["error"] is None
    assert (health["vms_total"], health["vms_on"]) == (148, 131)
    clusters = {c["name"]: c for c in health["clusters"]}
    assert set(clusters) == {"NX-PROD", "NX-DR", "NX-DEV"}
    assert clusters["NX-PROD"]["status"] == "critical" and clusters["NX-PROD"]["open_alerts"] == 3
    assert clusters["NX-DR"]["status"] == "healthy" and clusters["NX-PROD"]["nodes"] == 4
    assert health["open_alerts"] == 4 and health["critical_alerts"] == 1


def test_cluster_health_live_reads_v4_and_survives_a_failing_part(client, admin_headers, monkeypatch):
    settings = infra_service.get_settings()
    monkeypatch.setattr(settings, "prism_url", "https://pc.example:9440")
    clusters_body = {
        "data": [
            {"name": "CARAXES", "config": {"buildInfo": {"version": "6.10"}, "clusterFunction": ["AOS"]},
             "nodes": {"numberOfNodes": 3}},
            {"name": "non-prod-3-PC", "config": {"clusterFunction": ["PRISM_CENTRAL"]}},
        ]
    }  # fmt: skip

    def fake_request(self, method, path, body=None):
        if path.startswith(settings.prism_clusters_path):
            return clusters_body
        raise prism.PrismError("Prism Central answered 404 for the VM list")

    monkeypatch.setattr(prism.PrismClient, "_request", fake_request)
    health = client.get("/api/infra/health", headers=admin_headers).json()
    assert health["mode"] == "live"
    assert health["clusters"] == [
        {"name": "CARAXES", "version": "6.10", "nodes": 3, "open_alerts": 0, "critical": 0, "status": "healthy"}
    ]  # Prism Central itself is left out
    assert health["vms_total"] is None and "VMs:" in health["error"]


def test_cluster_health_is_admin_only(client, employee_headers):
    assert client.get("/api/infra/health", headers=employee_headers).status_code == 403


# -------------------------------- Teams alerts ------------------------------
def test_severe_alerts_are_posted_to_teams(client, admin_headers, team, sent_cards, monkeypatch):
    monkeypatch.setattr(infra_service.get_settings(), "teams_webhook_url", "https://teams.example/webhook")
    monkeypatch.setattr(infra_service.get_settings(), "public_url", "http://172.16.8.33")
    client.post("/api/infra/sync", headers=admin_headers)

    titles = [card["attachments"][0]["content"]["body"][1]["text"] for card in sent_cards]
    assert len(sent_cards) == 3  # 1 critical + 2 warnings; the info alert stays quiet
    assert "NCC health check finished with 2 warnings" not in titles
    critical = next(c["attachments"][0]["content"] for c in sent_cards if "CRITICAL" in str(c))
    facts = {f["title"]: f["value"] for f in critical["body"][2]["facts"]}
    assert facts["Affected"] == "Cluster NX-PROD" and facts["Assigned to"] in {"Rahul Menon", "Karthik Rao"}
    assert critical["actions"][0]["url"].startswith("http://172.16.8.33/admin/tasks?task=")


def test_no_teams_messages_without_a_webhook_or_below_the_threshold(
    client, admin_headers, team, sent_cards, monkeypatch
):
    client.post("/api/infra/sync", headers=admin_headers)
    assert sent_cards == []  # no webhook set
    monkeypatch.setattr(infra_service.get_settings(), "teams_webhook_url", "https://teams.example/webhook")
    monkeypatch.setattr(infra_service.get_settings(), "teams_min_severity", "critical")
    client.post("/api/infra/demo/alert", headers=admin_headers)
    assert all("CRITICAL" in str(card) for card in sent_cards)


def test_teams_test_message_and_status(client, admin_headers, employee_headers, monkeypatch):
    assert client.get("/api/teams/status", headers=admin_headers).json()["enabled"] is False
    assert client.post("/api/teams/test", headers=admin_headers).status_code == 422
    monkeypatch.setattr(infra_service.get_settings(), "teams_webhook_url", "https://teams.example/webhook")
    seen = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"1"

    def fake_urlopen(request, timeout):
        seen.append((request.full_url, request.get_method()))
        return FakeResponse()

    monkeypatch.setattr(teams, "urlopen", fake_urlopen)
    status = client.post("/api/teams/test", headers=admin_headers).json()
    assert status["enabled"] is True and status["last_sent"] and status["last_error"] is None
    assert seen == [("https://teams.example/webhook", "POST")]
    assert client.post("/api/teams/test", headers=employee_headers).status_code == 403


def test_only_open_tasks_count_in_workload_based_features(client, admin_headers, team, project, make_task):
    """Finishing tasks frees people up in both the suggestions and the brief's team load."""
    for n in range(5):
        task = make_task(project["id"], title=f"Job {n}", assignee_id=team["cloud"].id)
        finish(client, admin_headers, task["id"])
    load = next(
        s for s in client.get("/api/brief", headers=admin_headers).json()["sections"] if s["title"] == "Team load"
    )
    assert "Karthik Rao (0 open)" in load["items"][-1]["text"]
    assert TaskStatus.COMPLETED.value == "completed"
