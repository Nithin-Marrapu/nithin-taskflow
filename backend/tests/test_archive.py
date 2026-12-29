"""
Project archive and restore: who/when is recorded, archived projects are hidden and read-only.
"""

from tests.conftest import login


def archive(client, headers, project_id: int):
    """Archive a project through the API."""
    return client.post(f"/api/projects/{project_id}/archive", headers=headers)


def names(client, headers, **params) -> list[str]:
    """Names in the project list (active by default, or archived=true)."""
    return [p["name"] for p in client.get("/api/projects", params=params, headers=headers).json()]


# --------------------------- archive and restore -----------------------------
def test_archive_records_who_and_when(client, admin, admin_headers, project):
    response = archive(client, admin_headers, project["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["is_archived"] is True
    assert body["archived_at"] is not None
    assert body["archived_by"]["id"] == admin.id


def test_archived_project_moves_to_the_archived_list(client, admin_headers, project):
    archive(client, admin_headers, project["id"])

    assert project["name"] not in names(client, admin_headers)
    assert names(client, admin_headers, archived="true") == [project["name"]]
    # It can still be opened directly.
    assert client.get(f"/api/projects/{project['id']}", headers=admin_headers).status_code == 200


def test_restore_brings_it_back(client, admin_headers, project, make_task):
    task = make_task(project["id"], title="Kept task")
    archive(client, admin_headers, project["id"])

    response = client.post(f"/api/projects/{project['id']}/restore", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["is_archived"] is False
    assert response.json()["archived_by"] is None
    assert project["name"] in names(client, admin_headers)
    # Tasks were kept and are editable again.
    edit = client.patch(f"/api/tasks/{task['id']}", json={"title": "Edited again"}, headers=admin_headers)
    assert edit.status_code == 200


def test_cannot_archive_twice_or_restore_active(client, admin_headers, project):
    archive(client, admin_headers, project["id"])
    assert archive(client, admin_headers, project["id"]).status_code == 409
    client.post(f"/api/projects/{project['id']}/restore", headers=admin_headers)
    assert client.post(f"/api/projects/{project['id']}/restore", headers=admin_headers).status_code == 409


def test_archive_and_restore_are_in_the_activity_log(client, admin_headers, project):
    archive(client, admin_headers, project["id"])
    client.post(f"/api/projects/{project['id']}/restore", headers=admin_headers)

    actions = [e["action"] for e in client.get("/api/audit", headers=admin_headers).json()["items"]]

    assert "project.archived" in actions
    assert "project.restored" in actions


def test_nutanix_ops_project_cannot_be_archived(client, admin_headers):
    ops = client.post("/api/projects", json={"name": "Nutanix Ops"}, headers=admin_headers).json()
    assert archive(client, admin_headers, ops["id"]).status_code == 422


# ------------------------------ permissions ----------------------------------
def test_employee_cannot_archive_or_restore(client, admin_headers, employee_headers, project):
    assert archive(client, employee_headers, project["id"]).status_code == 403
    archive(client, admin_headers, project["id"])
    assert client.post(f"/api/projects/{project['id']}/restore", headers=employee_headers).status_code == 403


def test_archive_missing_project_is_404(client, admin_headers):
    assert archive(client, admin_headers, 999).status_code == 404


# ------------------------- read-only while archived --------------------------
def test_no_new_tasks_in_archived_project(client, admin_headers, project):
    archive(client, admin_headers, project["id"])

    response = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "Too late"}, headers=admin_headers)

    assert response.status_code == 409
    assert "archived" in response.json()["detail"]


def test_existing_tasks_are_kept_but_read_only(client, admin_headers, project, make_task, employee, employee_headers):
    task = make_task(project["id"], title="Old work", assignee_id=employee.id)
    archive(client, admin_headers, project["id"])

    # Still visible on the project page and directly...
    listed = client.get(f"/api/projects/{project['id']}/tasks", headers=admin_headers).json()
    assert [t["title"] for t in listed["items"]] == ["Old work"]
    assert client.get(f"/api/tasks/{task['id']}", headers=employee_headers).status_code == 200
    # ...but nothing can change.
    assert client.patch(f"/api/tasks/{task['id']}", json={"title": "New"}, headers=admin_headers).status_code == 409
    assert (
        client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=employee_headers).status_code
        == 409
    )
    moved = client.patch(f"/api/tasks/{task['id']}/move", json={"status": "review"}, headers=employee_headers)
    assert moved.status_code == 409
    comment = client.post(f"/api/tasks/{task['id']}/comments", json={"body": "hi"}, headers=employee_headers)
    assert comment.status_code == 409
    assert client.delete(f"/api/tasks/{task['id']}", headers=admin_headers).status_code == 409
    assert (
        client.patch(f"/api/projects/{project['id']}", json={"name": "Renamed"}, headers=admin_headers).status_code
        == 409
    )


def test_archived_tasks_leave_lists_board_and_dashboard(client, admin_headers, project, make_task):
    make_task(project["id"], title="Hidden later")
    other = client.post("/api/projects", json={"name": "Still Active"}, headers=admin_headers).json()
    make_task(other["id"], title="Visible")
    archive(client, admin_headers, project["id"])

    all_tasks = [t["title"] for t in client.get("/api/tasks", headers=admin_headers).json()["items"]]
    board = client.get("/api/tasks/board", headers=admin_headers).json()
    board_titles = [t["title"] for c in board["columns"] for t in c["tasks"]]
    summary = client.get("/api/dashboard", headers=admin_headers).json()

    assert all_tasks == ["Visible"]
    assert board_titles == ["Visible"]
    assert summary["total_tasks"] == 1
    assert summary["total_projects"] == 1


def test_project_can_be_deleted_from_the_archive(client, admin_headers, project):
    archive(client, admin_headers, project["id"])
    assert client.delete(f"/api/projects/{project['id']}", headers=admin_headers).status_code == 204


def test_employee_sees_own_archived_projects(client, admin_headers, project, make_task, employee):
    make_task(project["id"], assignee_id=employee.id)
    archive(client, admin_headers, project["id"])
    headers = login(client, employee)

    assert names(client, headers) == []
    assert names(client, headers, archived="true") == [project["name"]]
