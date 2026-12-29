"""
Issue tracking: raising, the status lifecycle (with reopen), assignment, comments,
history, notifications and who may do what.
"""

import pytest

from tests.conftest import login


def raise_issue(client, headers, project_id: int, **fields):
    """POST a new issue and return the response."""
    body = {"title": "Login page crashes", "severity": "high", **fields}
    return client.post(f"/api/projects/{project_id}/issues", json=body, headers=headers)


def move(client, headers, issue_id: int, status: str, note: str | None = None):
    return client.post(f"/api/issues/{issue_id}/status", json={"status": status, "note": note}, headers=headers)


def notifications(client, user) -> list[dict]:
    return client.get("/api/notifications", headers=login(client, user)).json()["items"]


@pytest.fixture
def member_project(client, project, make_task, employee, other_employee):
    """A project where both employees are members (each has a task in it)."""
    make_task(project["id"], title="Employee task", assignee_id=employee.id)
    make_task(project["id"], title="Other task", assignee_id=other_employee.id)
    return project


# ------------------------------------ raise -----------------------------------
def test_member_raises_issue(client, member_project, employee, employee_headers):
    response = raise_issue(client, employee_headers, member_project["id"], description="Steps: open /login")

    assert response.status_code == 201, response.text
    issue = response.json()
    assert issue["status"] == "open"
    assert issue["severity"] == "high"
    assert issue["reporter"]["id"] == employee.id
    assert issue["project_name"] == member_project["name"]
    assert issue["is_open"] is True
    assert set(issue["allowed_next"]) == {"in_progress", "resolved", "closed"}  # reporter may close


def test_non_member_cannot_raise_or_see(client, project, employee_headers):
    # The employee has no task in this project, so it looks like it doesn't exist.
    assert raise_issue(client, employee_headers, project["id"]).status_code == 404
    assert client.get(f"/api/projects/{project['id']}/issues", headers=employee_headers).status_code == 404


def test_issue_can_link_a_task_in_the_same_project(client, admin_headers, project, make_task):
    task = make_task(project["id"], title="Build login")
    other = client.post("/api/projects", json={"name": "Other Project"}, headers=admin_headers).json()
    foreign = make_task(other["id"], title="Elsewhere")

    linked = raise_issue(client, admin_headers, project["id"], task_id=task["id"])
    wrong = raise_issue(client, admin_headers, project["id"], task_id=foreign["id"])

    assert linked.json()["task_title"] == "Build login"
    assert wrong.status_code == 422


@pytest.mark.parametrize("bad", [{"title": "  "}, {"title": "ok", "severity": "urgent"}])
def test_invalid_issue_is_rejected(client, admin_headers, project, bad):
    assert raise_issue(client, admin_headers, project["id"], **bad).status_code == 422


# ---------------------------------- lifecycle ---------------------------------
def test_full_lifecycle_and_reopen(client, admin_headers, member_project, employee, employee_headers):
    issue = raise_issue(client, admin_headers, member_project["id"], assignee_id=employee.id).json()

    # The assignee works on it and resolves it...
    assert move(client, employee_headers, issue["id"], "in_progress").json()["status"] == "in_progress"
    resolved = move(client, employee_headers, issue["id"], "resolved", note="Fixed in build 42").json()
    assert resolved["resolved_at"] is not None
    # ...the reporter (admin) closes it...
    closed = move(client, admin_headers, issue["id"], "closed").json()
    assert closed["closed_at"] is not None and closed["is_open"] is False
    # ...and it can be reopened.
    reopened = move(client, admin_headers, issue["id"], "open").json()
    assert reopened["status"] == "open"
    assert reopened["resolved_at"] is None and reopened["closed_at"] is None

    history = [e["message"] for e in client.get(f"/api/issues/{issue['id']}/history", headers=admin_headers).json()]
    assert any("reopened" in line for line in history)
    assert any("In progress to Resolved" in line for line in history)
    # The note was added as a comment.
    comments = client.get(f"/api/issues/{issue['id']}/comments", headers=admin_headers).json()
    assert [c["body"] for c in comments] == ["Fixed in build 42"]


def test_invalid_transition_is_refused(client, admin_headers, project):
    issue = raise_issue(client, admin_headers, project["id"]).json()
    move(client, admin_headers, issue["id"], "closed")

    response = move(client, admin_headers, issue["id"], "resolved")  # closed → resolved isn't allowed

    assert response.status_code == 422
    assert "Allowed next: Open" in response.json()["detail"]


def test_same_status_is_refused(client, admin_headers, project):
    issue = raise_issue(client, admin_headers, project["id"]).json()
    assert move(client, admin_headers, issue["id"], "open").status_code == 422


def test_assignee_cannot_close_but_reporter_can(client, admin_headers, member_project, employee, employee_headers):
    issue = raise_issue(client, admin_headers, member_project["id"], assignee_id=employee.id).json()
    move(client, employee_headers, issue["id"], "resolved")

    detail = client.get(f"/api/issues/{issue['id']}", headers=employee_headers).json()
    assert "closed" not in detail["allowed_next"]
    assert move(client, employee_headers, issue["id"], "closed").status_code == 403
    assert move(client, admin_headers, issue["id"], "closed").status_code == 200


def test_bystander_cannot_change_status(client, member_project, employee_headers, other_employee):
    issue = raise_issue(client, login(client, other_employee), member_project["id"]).json()

    # The employee is a project member, so they can see it, but it isn't theirs to move.
    assert client.get(f"/api/issues/{issue['id']}", headers=employee_headers).json()["allowed_next"] == []
    assert move(client, employee_headers, issue["id"], "in_progress").status_code == 403


# --------------------------------- assignment ---------------------------------
def test_reassign_and_notify(client, admin_headers, member_project, employee, other_employee):
    issue = raise_issue(client, admin_headers, member_project["id"], assignee_id=employee.id).json()

    response = client.patch(
        f"/api/issues/{issue['id']}", json={"assignee_id": other_employee.id}, headers=admin_headers
    )

    assert response.json()["assignee"]["id"] == other_employee.id
    assert any(
        n["kind"] == "issue_assigned" and n["issue_id"] == issue["id"] for n in notifications(client, other_employee)
    )


def test_assignee_must_be_a_project_member(client, admin_headers, project, employee):
    # The employee has no task in the project.
    response = raise_issue(client, admin_headers, project["id"], assignee_id=employee.id)
    assert response.status_code == 422
    assert "isn't a member" in response.json()["detail"]


def test_only_admin_or_reporter_can_edit(client, admin_headers, member_project, employee_headers, other_employee):
    issue = raise_issue(client, admin_headers, member_project["id"]).json()
    assert (
        client.patch(f"/api/issues/{issue['id']}", json={"title": "Mine now"}, headers=employee_headers).status_code
        == 403
    )

    own = raise_issue(client, login(client, other_employee), member_project["id"]).json()
    edited = client.patch(
        f"/api/issues/{own['id']}", json={"severity": "critical"}, headers=login(client, other_employee)
    )
    assert edited.json()["severity"] == "critical"


# ------------------------------ comments and lists ----------------------------
def test_comment_notifies_reporter_and_assignee(
    client, admin, admin_headers, member_project, employee, employee_headers
):
    issue = raise_issue(client, admin_headers, member_project["id"], assignee_id=employee.id).json()

    response = client.post(f"/api/issues/{issue['id']}/comments", json={"body": "On it"}, headers=employee_headers)

    assert response.status_code == 201
    assert any(n["kind"] == "issue_comment" for n in notifications(client, admin))
    assert not any(n["kind"] == "issue_comment" for n in notifications(client, employee))  # not the author


def test_creating_notifies_admins_and_task_owner(client, admin, member_project, make_task, employee, other_employee):
    task = client.get(f"/api/projects/{member_project['id']}/tasks", headers=login(client, admin)).json()["items"]
    employee_task = next(t for t in task if t["title"] == "Employee task")

    raise_issue(client, login(client, other_employee), member_project["id"], task_id=employee_task["id"])

    assert any(n["kind"] == "issue_created" for n in notifications(client, admin))
    assert any(n["kind"] == "issue_created" for n in notifications(client, employee))


def test_status_change_notifies_reporter(
    client, admin_headers, member_project, employee, employee_headers, other_employee
):
    issue = raise_issue(client, login(client, other_employee), member_project["id"]).json()
    client.patch(f"/api/issues/{issue['id']}", json={"assignee_id": employee.id}, headers=admin_headers)

    move(client, employee_headers, issue["id"], "resolved")

    assert any(
        n["kind"] == "issue_status" and "Resolved" in n["message"] for n in notifications(client, other_employee)
    )


def test_list_filters_counts_and_order(client, admin_headers, project):
    raise_issue(client, admin_headers, project["id"], title="Low thing", severity="low")
    critical = raise_issue(client, admin_headers, project["id"], title="Prod down", severity="critical").json()
    done = raise_issue(client, admin_headers, project["id"], title="Old bug", severity="critical").json()
    move(client, admin_headers, done["id"], "closed")

    everything = client.get(f"/api/projects/{project['id']}/issues", headers=admin_headers).json()
    only_open = client.get("/api/issues", params={"open_only": "true"}, headers=admin_headers).json()
    found = client.get("/api/issues", params={"search": "prod"}, headers=admin_headers).json()

    # Open first (most severe first), closed last.
    assert [i["title"] for i in everything["items"]] == ["Prod down", "Low thing", "Old bug"]
    assert everything["counts"] == {"open": 2, "in_progress": 0, "resolved": 0, "closed": 1}
    assert only_open["total"] == 2
    assert [i["id"] for i in found["items"]] == [critical["id"]]


def test_employee_only_sees_issues_in_their_projects(client, admin_headers, member_project, employee_headers):
    raise_issue(client, admin_headers, member_project["id"], title="Visible one")
    hidden = client.post("/api/projects", json={"name": "Secret Project"}, headers=admin_headers).json()
    secret = raise_issue(client, admin_headers, hidden["id"], title="Hidden one").json()

    titles = [i["title"] for i in client.get("/api/issues", headers=employee_headers).json()["items"]]

    assert titles == ["Visible one"]
    assert client.get(f"/api/issues/{secret['id']}", headers=employee_headers).status_code == 404


# ----------------------------- archive and delete -----------------------------
def test_archived_project_issues_are_read_only(client, admin_headers, project):
    issue = raise_issue(client, admin_headers, project["id"]).json()
    client.post(f"/api/projects/{project['id']}/archive", headers=admin_headers)

    assert raise_issue(client, admin_headers, project["id"]).status_code == 409
    assert move(client, admin_headers, issue["id"], "in_progress").status_code == 409
    assert (
        client.post(f"/api/issues/{issue['id']}/comments", json={"body": "x"}, headers=admin_headers).status_code == 409
    )
    assert client.get(f"/api/issues/{issue['id']}", headers=admin_headers).json()["allowed_next"] == []


def test_only_admins_delete_issues(client, admin_headers, member_project, employee_headers):
    issue = raise_issue(client, employee_headers, member_project["id"]).json()
    assert client.delete(f"/api/issues/{issue['id']}", headers=employee_headers).status_code == 403
    assert client.delete(f"/api/issues/{issue['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/issues/{issue['id']}", headers=admin_headers).status_code == 404


def test_issue_actions_are_in_the_activity_log(client, admin_headers, project):
    issue = raise_issue(client, admin_headers, project["id"]).json()
    move(client, admin_headers, issue["id"], "resolved")

    actions = {e["action"] for e in client.get("/api/audit", headers=admin_headers).json()["items"]}

    assert {"issue.created", "issue.status_changed"} <= actions
