"""
Project members: admins add people to a project, and those people can then open it,
see and add project files, and see and raise its issues, without needing a task there.
"""

from tests.conftest import login

PDF = b"%PDF-1.4\n%sample\n"


def add(client, headers, project_id: int, user_id: int):
    return client.post(f"/api/projects/{project_id}/members", json={"user_id": user_id}, headers=headers)


def member_names(client, headers, project_id: int) -> list[str]:
    response = client.get(f"/api/projects/{project_id}/members", headers=headers)
    assert response.status_code == 200, response.text
    return [m["user"]["full_name"] for m in response.json()]


# ---------------------------------- adding ------------------------------------
def test_admin_adds_member_who_is_notified(client, admin_headers, project, employee):
    response = add(client, admin_headers, project["id"], employee.id)

    assert response.status_code == 201
    member = response.json()[0]
    assert member["user"]["id"] == employee.id
    assert member["added_by"] is not None and member["via_task"] is False
    notes = client.get("/api/notifications", headers=login(client, employee)).json()["items"]
    assert any(n["kind"] == "project_added" and project["name"] in n["message"] for n in notes)


def test_member_can_open_the_project_without_tasks(client, admin_headers, project, employee):
    headers = login(client, employee)
    assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 404

    add(client, admin_headers, project["id"], employee.id)

    assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 200
    assert [p["name"] for p in client.get("/api/projects", headers=headers).json()] == [project["name"]]


def test_member_count_on_projects(client, admin_headers, project, make_task, employee, other_employee):
    add(client, admin_headers, project["id"], employee.id)
    make_task(project["id"], assignee_id=other_employee.id)
    make_task(project["id"], assignee_id=employee.id)  # already a member: counted once

    listed = client.get(f"/api/projects/{project['id']}", headers=admin_headers).json()

    assert listed["member_count"] == 2


def test_task_assignees_are_listed_as_members(client, admin_headers, project, make_task, employee, other_employee):
    add(client, admin_headers, project["id"], employee.id)
    make_task(project["id"], assignee_id=other_employee.id)

    members = client.get(f"/api/projects/{project['id']}/members", headers=admin_headers).json()
    by_name = {m["user"]["full_name"]: m for m in members}

    assert by_name[other_employee.full_name]["via_task"] is True
    assert by_name[employee.full_name]["via_task"] is False


# ------------------------------- files and issues -----------------------------
def test_member_sees_and_adds_project_files(client, admin_headers, project, employee):
    client.post(f"/api/projects/{project['id']}/attachments", files={"file": ("plan.pdf", PDF)}, headers=admin_headers)
    add(client, admin_headers, project["id"], employee.id)
    headers = login(client, employee)

    files = client.get(f"/api/projects/{project['id']}/attachments", headers=headers).json()
    assert [f["original_name"] for f in files] == ["plan.pdf"]
    assert client.get(files[0]["download_url"], headers=headers).status_code == 200

    upload = client.post(
        f"/api/projects/{project['id']}/attachments", files={"file": ("notes.pdf", PDF)}, headers=headers
    )
    assert upload.status_code == 201


def test_non_member_cannot_see_or_add_project_files(client, admin_headers, project, employee):
    headers = login(client, employee)
    assert client.get(f"/api/projects/{project['id']}/attachments", headers=headers).status_code == 404
    upload = client.post(f"/api/projects/{project['id']}/attachments", files={"file": ("x.pdf", PDF)}, headers=headers)
    assert upload.status_code == 404


def test_member_sees_and_raises_issues_and_can_be_assigned(client, admin_headers, project, employee):
    add(client, admin_headers, project["id"], employee.id)
    headers = login(client, employee)

    raised = client.post(f"/api/projects/{project['id']}/issues", json={"title": "Spec unclear"}, headers=headers)
    assigned = client.post(
        f"/api/projects/{project['id']}/issues",
        json={"title": "Review diagram", "assignee_id": employee.id},
        headers=admin_headers,
    )

    assert raised.status_code == 201
    assert assigned.status_code == 201
    assert len(client.get(f"/api/projects/{project['id']}/issues", headers=headers).json()["items"]) == 2


def test_member_still_only_sees_own_tasks(client, admin_headers, project, make_task, employee, other_employee):
    make_task(project["id"], title="Someone else's work", assignee_id=other_employee.id)
    add(client, admin_headers, project["id"], employee.id)

    tasks = client.get(f"/api/projects/{project['id']}/tasks", headers=login(client, employee)).json()["items"]

    assert tasks == []


# ------------------------------ rules and removal -----------------------------
def test_cannot_add_twice_or_add_admins_or_missing_users(client, admin, admin_headers, project, employee):
    add(client, admin_headers, project["id"], employee.id)
    assert add(client, admin_headers, project["id"], employee.id).status_code == 409
    assert add(client, admin_headers, project["id"], admin.id).status_code == 422
    assert add(client, admin_headers, project["id"], 9999).status_code == 404


def test_only_admins_manage_members(client, admin_headers, project, employee, other_employee):
    add(client, admin_headers, project["id"], employee.id)
    headers = login(client, employee)

    assert add(client, headers, project["id"], other_employee.id).status_code == 403
    assert client.delete(f"/api/projects/{project['id']}/members/{employee.id}", headers=headers).status_code == 403
    # Members can see who else is in the project.
    assert member_names(client, headers, project["id"]) == [employee.full_name]


def test_remove_member_takes_access_away(client, admin_headers, project, employee):
    add(client, admin_headers, project["id"], employee.id)

    response = client.delete(f"/api/projects/{project['id']}/members/{employee.id}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == []
    assert client.get(f"/api/projects/{project['id']}", headers=login(client, employee)).status_code == 404


def test_removing_someone_who_was_not_added_is_404(client, admin_headers, project, make_task, employee):
    make_task(project["id"], assignee_id=employee.id)  # member through a task only
    response = client.delete(f"/api/projects/{project['id']}/members/{employee.id}", headers=admin_headers)
    assert response.status_code == 404


def test_member_changes_are_logged_and_blocked_when_archived(client, admin_headers, project, employee):
    add(client, admin_headers, project["id"], employee.id)
    actions = {e["action"] for e in client.get("/api/audit", headers=admin_headers).json()["items"]}
    assert "project.member_added" in actions

    client.post(f"/api/projects/{project['id']}/archive", headers=admin_headers)
    response = client.delete(f"/api/projects/{project['id']}/members/{employee.id}", headers=admin_headers)
    assert response.status_code == 409
