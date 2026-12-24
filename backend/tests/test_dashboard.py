"""Dashboard tests: totals, status breakdown and workload per employee."""

from tests.conftest import login


def test_dashboard_on_empty_database_is_all_zero(client, admin_headers):
    body = client.get("/api/dashboard", headers=admin_headers).json()

    assert body["total_projects"] == 0
    assert body["total_tasks"] == 0
    assert body["completion_rate"] == 0  # no division by zero
    assert body["tasks_by_employee"] == []


def test_dashboard_counts_for_admin(client, admin_headers, project, make_task, employee, other_employee):
    make_task(project["id"], assignee_id=employee.id, status="completed")
    make_task(project["id"], assignee_id=employee.id, status="in_progress")
    make_task(project["id"], assignee_id=other_employee.id)
    make_task(project["id"])  # unassigned

    body = client.get("/api/dashboard", headers=admin_headers).json()

    assert body["total_projects"] == 1
    assert body["total_tasks"] == 4
    assert body["completed_tasks"] == 1
    assert body["in_progress_tasks"] == 1
    assert body["todo_tasks"] == 2
    assert body["pending_tasks"] == 3
    assert body["completion_rate"] == 25

    workload = {row["full_name"]: row for row in body["tasks_by_employee"]}
    assert workload[employee.full_name]["total"] == 2
    assert workload[other_employee.full_name]["todo"] == 1
    assert workload["Unassigned"]["total"] == 1


def test_employee_with_no_tasks_still_appears_in_workload(client, admin_headers, employee):
    body = client.get("/api/dashboard", headers=admin_headers).json()
    assert body["tasks_by_employee"][0]["full_name"] == employee.full_name
    assert body["tasks_by_employee"][0]["total"] == 0


def test_employee_dashboard_only_counts_their_tasks(client, project, make_task, employee, other_employee):
    make_task(project["id"], assignee_id=employee.id, status="completed")
    make_task(project["id"], assignee_id=other_employee.id)
    make_task(project["id"], assignee_id=other_employee.id)

    body = client.get("/api/dashboard", headers=login(client, employee)).json()

    assert body["total_tasks"] == 1
    assert body["completed_tasks"] == 1
    assert body["completion_rate"] == 100
    assert [row["full_name"] for row in body["tasks_by_employee"]] == [employee.full_name]


def test_health_check(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "connected"}


def test_dashboard_project_filter(client, admin_headers, project, make_task, employee):
    """With project_id, every number only counts that project's tasks."""
    other = client.post("/api/projects", json={"name": "Mobile App"}, headers=admin_headers).json()
    make_task(project["id"], assignee_id=employee.id)
    make_task(project["id"], assignee_id=employee.id, status="completed")
    make_task(other["id"], assignee_id=employee.id)

    body = client.get(f"/api/dashboard?project_id={project['id']}", headers=admin_headers).json()
    assert body["total_projects"] == 1
    assert body["total_tasks"] == 2
    assert body["completion_rate"] == 50
    workload = {row["full_name"]: row for row in body["tasks_by_employee"]}
    assert workload[employee.full_name]["total"] == 2

    assert client.get("/api/dashboard?project_id=9999", headers=admin_headers).status_code == 404


def test_employee_cannot_filter_dashboard_by_others_project(client, project, make_task, other_employee, employee):
    """An employee with no tasks in a project gets 404, just like on the project page."""
    make_task(project["id"], assignee_id=other_employee.id)
    response = client.get(f"/api/dashboard?project_id={project['id']}", headers=login(client, employee))
    assert response.status_code == 404
