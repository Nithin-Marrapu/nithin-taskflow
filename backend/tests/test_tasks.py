"""Task tests: creation, assignment rules, filters, sorting, permissions and history."""

from datetime import date, timedelta

from tests.conftest import login

TOMORROW = (date.today() + timedelta(days=1)).isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()


# ------------------------------- Creating tasks -------------------------------
def test_create_task_assigned_to_employee(client, project, make_task, employee):
    task = make_task(
        project["id"], title="Build login API", priority="high", assignee_id=employee.id, due_date=TOMORROW
    )

    assert task["status"] == "todo"  # default status
    assert task["priority"] == "high"
    assert task["assignee"]["full_name"] == employee.full_name
    assert task["project_name"] == project["name"]
    assert task["is_overdue"] is False


def test_task_in_missing_project_returns_404(client, admin_headers):
    response = client.post("/api/projects/9999/tasks", json={"title": "Orphan"}, headers=admin_headers)
    assert response.status_code == 404


def test_invalid_task_details_are_rejected(client, admin_headers, project):
    url = f"/api/projects/{project['id']}/tasks"
    cases = [
        {"title": ""},  # empty title
        {"title": "x"},  # too short
        {"title": "Valid", "status": "done"},  # status not in the allowed list
        {"title": "Valid", "priority": "urgent"},  # priority not in the allowed list
        {"title": "Valid", "due_date": YESTERDAY},  # due date in the past
        {"title": "Valid", "due_date": "31-12-2030"},  # wrong date format
    ]
    for payload in cases:
        assert client.post(url, json=payload, headers=admin_headers).status_code == 422, payload


def test_cannot_assign_to_unknown_inactive_or_admin_user(client, admin_headers, project, admin, make_user):
    url = f"/api/projects/{project['id']}/tasks"
    inactive = make_user("Left", active=False)

    assert client.post(url, json={"title": "T1", "assignee_id": 9999}, headers=admin_headers).status_code == 404
    assert client.post(url, json={"title": "T2", "assignee_id": inactive.id}, headers=admin_headers).status_code == 422
    assert client.post(url, json={"title": "T3", "assignee_id": admin.id}, headers=admin_headers).status_code == 422


def test_employee_cannot_create_tasks(client, employee_headers, project):
    response = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "Mine"}, headers=employee_headers)
    assert response.status_code == 403


# ------------------------------- Updating tasks -------------------------------
def test_admin_can_update_and_reassign(client, admin_headers, project, make_task, employee, other_employee):
    task = make_task(project["id"], assignee_id=employee.id)

    response = client.patch(
        f"/api/tasks/{task['id']}",
        json={"title": "Renamed task", "priority": "low", "assignee_id": other_employee.id},
        headers=admin_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Renamed task"
    assert body["priority"] == "low"
    assert body["assignee"]["id"] == other_employee.id


def test_admin_can_unassign_task(client, admin_headers, project, make_task, employee):
    task = make_task(project["id"], assignee_id=employee.id)
    response = client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": None}, headers=admin_headers)
    assert response.json()["assignee"] is None


def test_completing_a_task_sets_and_clears_completed_at(client, admin_headers, project, make_task):
    task = make_task(project["id"])

    done = client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=admin_headers).json()
    assert done["completed_at"] is not None

    reopened = client.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}, headers=admin_headers).json()
    assert reopened["completed_at"] is None


def test_employee_can_change_status_of_own_task(client, project, make_task, employee):
    task = make_task(project["id"], assignee_id=employee.id)
    response = client.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}, headers=login(client, employee))
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"


def test_employee_cannot_edit_other_fields(client, project, make_task, employee):
    task = make_task(project["id"], assignee_id=employee.id)
    response = client.patch(
        f"/api/tasks/{task['id']}", json={"title": "Changed", "priority": "high"}, headers=login(client, employee)
    )
    assert response.status_code == 403
    assert "priority" in response.json()["detail"] and "title" in response.json()["detail"]


def test_employee_cannot_see_or_change_someone_elses_task(client, project, make_task, employee, other_employee):
    task = make_task(project["id"], assignee_id=other_employee.id)
    headers = login(client, employee)

    assert client.get(f"/api/tasks/{task['id']}", headers=headers).status_code == 404
    assert client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=headers).status_code == 404


def test_missing_task_returns_404(client, admin_headers):
    assert client.get("/api/tasks/9999", headers=admin_headers).status_code == 404
    assert client.patch("/api/tasks/9999", json={"status": "completed"}, headers=admin_headers).status_code == 404
    assert client.delete("/api/tasks/9999", headers=admin_headers).status_code == 404


def test_delete_task(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    assert client.delete(f"/api/tasks/{task['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/tasks/{task['id']}", headers=admin_headers).status_code == 404


# -------------------------- Filters, search, sorting --------------------------
def test_filter_by_status_and_assignee(client, admin_headers, project, make_task, employee, other_employee):
    make_task(project["id"], title="Ravi todo", assignee_id=employee.id)
    make_task(project["id"], title="Ravi done", assignee_id=employee.id, status="completed")
    make_task(project["id"], title="Priya todo", assignee_id=other_employee.id)
    make_task(project["id"], title="Nobody todo")

    def titles(query: str) -> list[str]:
        """Fetch the project's tasks with a query string and return their titles, sorted."""
        items = client.get(f"/api/projects/{project['id']}/tasks?{query}", headers=admin_headers).json()["items"]
        return sorted(task["title"] for task in items)

    assert titles("status=completed") == ["Ravi done"]
    assert titles(f"assignee_id={employee.id}") == ["Ravi done", "Ravi todo"]
    assert titles(f"assignee_id={employee.id}&status=todo") == ["Ravi todo"]
    assert titles("assignee_id=0") == ["Nobody todo"]  # 0 = unassigned


def test_search_matches_title_and_description_ignoring_case(client, admin_headers, project, make_task):
    make_task(project["id"], title="Fix LOGIN bug")
    make_task(project["id"], title="Update docs", description="Explain the login flow")
    make_task(project["id"], title="Unrelated work")

    items = client.get("/api/tasks?search=login", headers=admin_headers).json()["items"]
    assert sorted(t["title"] for t in items) == ["Fix LOGIN bug", "Update docs"]


def test_sort_by_priority_uses_real_order_not_alphabetical(client, admin_headers, project, make_task):
    make_task(project["id"], title="Low one", priority="low")
    make_task(project["id"], title="High one", priority="high")
    make_task(project["id"], title="Medium one", priority="medium")

    items = client.get("/api/tasks?sort_by=priority&order=desc", headers=admin_headers).json()["items"]
    assert [t["priority"] for t in items] == ["high", "medium", "low"]


def test_sort_by_creation_date(client, admin_headers, project, make_task):
    for title in ("First", "Second", "Third"):
        make_task(project["id"], title=title)

    newest_first = client.get("/api/tasks?sort_by=created_at&order=desc", headers=admin_headers).json()["items"]
    oldest_first = client.get("/api/tasks?sort_by=created_at&order=asc", headers=admin_headers).json()["items"]
    assert [t["title"] for t in newest_first] == ["Third", "Second", "First"]
    assert [t["title"] for t in oldest_first] == ["First", "Second", "Third"]


def test_pagination_returns_total(client, admin_headers, project, make_task):
    for i in range(5):
        make_task(project["id"], title=f"Task {i}")

    page = client.get("/api/tasks?limit=2&offset=0", headers=admin_headers).json()
    assert len(page["items"]) == 2
    assert page["total"] == 5


def test_invalid_filter_values_are_rejected(client, admin_headers):
    assert client.get("/api/tasks?status=finished", headers=admin_headers).status_code == 422
    assert client.get("/api/tasks?sort_by=name", headers=admin_headers).status_code == 422
    assert client.get("/api/tasks?limit=0", headers=admin_headers).status_code == 422


def test_employee_my_tasks_only_shows_their_own(client, project, make_task, employee, other_employee):
    make_task(project["id"], title="Mine", assignee_id=employee.id)
    make_task(project["id"], title="Not mine", assignee_id=other_employee.id)

    items = client.get("/api/tasks", headers=login(client, employee)).json()["items"]
    assert [t["title"] for t in items] == ["Mine"]


def test_overdue_flag_and_filter(client, admin_headers, project, make_task, db):
    from app.models import Task

    task = make_task(project["id"], title="Late task")
    # Set a past due date directly (the API refuses past dates on new tasks).
    db.get(Task, task["id"]).due_date = date.today() - timedelta(days=2)
    db.commit()

    body = client.get(f"/api/tasks/{task['id']}", headers=admin_headers).json()
    assert body["is_overdue"] is True
    overdue = client.get("/api/tasks?overdue_only=true", headers=admin_headers).json()
    assert [t["title"] for t in overdue["items"]] == ["Late task"]


# ------------------------------- Activity history -------------------------------
def test_activity_log_records_changes(client, admin_headers, project, make_task, employee):
    task = make_task(project["id"], assignee_id=employee.id)
    client.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}, headers=login(client, employee))

    history = client.get(f"/api/tasks/{task['id']}/activity", headers=admin_headers).json()
    actions = [entry["action"] for entry in history]

    assert actions == ["status_changed", "assigned", "created"]  # newest first
    assert history[0]["actor_name"] == employee.full_name


def test_filter_by_due_date_range(client, admin_headers, project, make_task):
    """due_from / due_to keep only tasks due inside the range (tasks with no due date never match)."""
    today = date.today()
    make_task(project["id"], title="Due soon", due_date=(today + timedelta(days=2)).isoformat())
    make_task(project["id"], title="Due later", due_date=(today + timedelta(days=20)).isoformat())
    make_task(project["id"], title="No due date")

    def titles(query: str) -> set[str]:
        body = client.get(f"/api/tasks?{query}", headers=admin_headers).json()
        return {task["title"] for task in body["items"]}

    week_end = (today + timedelta(days=7)).isoformat()
    assert titles(f"due_to={week_end}") == {"Due soon"}
    assert titles(f"due_from={week_end}") == {"Due later"}
    assert titles(f"due_from={today.isoformat()}&due_to={week_end}") == {"Due soon"}


def test_due_date_range_must_be_in_order(client, admin_headers):
    """'From' after 'to' is a clear 422, not a silently empty list."""
    today = date.today()
    response = client.get(
        f"/api/tasks?due_from={(today + timedelta(days=5)).isoformat()}&due_to={today.isoformat()}",
        headers=admin_headers,
    )
    assert response.status_code == 422
    assert "Due from" in response.json()["detail"]
