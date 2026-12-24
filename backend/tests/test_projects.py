"""Project CRUD, visibility and progress tests."""

from tests.conftest import login


def test_create_and_list_projects(client, admin_headers):
    created = client.post(
        "/api/projects", json={"name": "  Mobile App  ", "deadline": "2030-01-31"}, headers=admin_headers
    )
    assert created.status_code == 201
    assert created.json()["name"] == "Mobile App"  # surrounding spaces trimmed

    projects = client.get("/api/projects", headers=admin_headers).json()
    assert [p["name"] for p in projects] == ["Mobile App"]


def test_project_with_no_tasks_has_zero_progress(client, admin_headers, project):
    """Edge case from the brief: a project with no tasks."""
    body = client.get(f"/api/projects/{project['id']}", headers=admin_headers).json()
    assert body["task_count"] == 0
    assert body["progress_percent"] == 0  # no division by zero

    tasks = client.get(f"/api/projects/{project['id']}/tasks", headers=admin_headers).json()
    assert tasks == {"items": [], "total": 0}


def test_project_progress_counts_tasks(client, admin_headers, project, make_task):
    make_task(project["id"], title="Done one", status="completed")
    make_task(project["id"], title="Working", status="in_progress")
    make_task(project["id"], title="Not started")
    make_task(project["id"], title="Done two", status="completed")

    body = client.get(f"/api/projects/{project['id']}", headers=admin_headers).json()
    assert body["task_count"] == 4
    assert body["completed_count"] == 2
    assert body["in_progress_count"] == 1
    assert body["todo_count"] == 1
    assert body["progress_percent"] == 50


def test_duplicate_project_name_is_rejected(client, admin_headers, project):
    response = client.post("/api/projects", json={"name": "website redesign"}, headers=admin_headers)
    assert response.status_code == 409


def test_project_name_is_required(client, admin_headers):
    response = client.post("/api/projects", json={"name": ""}, headers=admin_headers)
    assert response.status_code == 422


def test_update_project(client, admin_headers, project):
    response = client.patch(
        f"/api/projects/{project['id']}",
        json={"status": "on_hold", "description": "Paused for budget"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "on_hold"
    assert response.json()["description"] == "Paused for budget"


def test_delete_project_also_deletes_its_tasks(client, admin_headers, project, make_task):
    task = make_task(project["id"])

    assert client.delete(f"/api/projects/{project['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/projects/{project['id']}", headers=admin_headers).status_code == 404
    assert client.get(f"/api/tasks/{task['id']}", headers=admin_headers).status_code == 404


def test_missing_project_returns_404(client, admin_headers):
    assert client.get("/api/projects/9999", headers=admin_headers).status_code == 404
    assert client.patch("/api/projects/9999", json={"name": "Nope"}, headers=admin_headers).status_code == 404
    assert client.delete("/api/projects/9999", headers=admin_headers).status_code == 404


def test_employee_cannot_create_or_delete_projects(client, employee_headers, project):
    assert client.post("/api/projects", json={"name": "Mine"}, headers=employee_headers).status_code == 403
    assert client.delete(f"/api/projects/{project['id']}", headers=employee_headers).status_code == 403


def test_employee_only_sees_projects_with_their_tasks(
    client, admin_headers, employee, other_employee, make_task
):
    project_a = client.post("/api/projects", json={"name": "Project A"}, headers=admin_headers).json()
    project_b = client.post("/api/projects", json={"name": "Project B"}, headers=admin_headers).json()
    make_task(project_a["id"], assignee_id=employee.id)
    make_task(project_b["id"], assignee_id=other_employee.id)

    headers = login(client, employee)
    visible = [p["name"] for p in client.get("/api/projects", headers=headers).json()]

    assert visible == ["Project A"]
    assert client.get(f"/api/projects/{project_b['id']}", headers=headers).status_code == 404


def test_search_projects_by_name(client, admin_headers):
    for name in ("Payroll System", "Payment Gateway", "HR Portal"):
        client.post("/api/projects", json={"name": name}, headers=admin_headers)

    found = client.get("/api/projects?search=pay", headers=admin_headers).json()
    assert sorted(p["name"] for p in found) == ["Payment Gateway", "Payroll System"]
