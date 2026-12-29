"""
Notification rules from the assignment scope: assignment, reassignment, status changes,
issues, read/unread, and that people only ever see their own notifications.
"""

from tests.conftest import login


def inbox(client, user) -> dict:
    """The user's bell: {items, unread_count}."""
    return client.get("/api/notifications", headers=login(client, user)).json()


def kinds(client, user) -> list[str]:
    return [n["kind"] for n in inbox(client, user)["items"]]


# --------------------------- assignment and reassignment ---------------------------
def test_assignment_notifies_the_assignee(client, admin_headers, project, employee):
    client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Write docs", "assignee_id": employee.id},
        headers=admin_headers,
    )
    assert "assigned" in kinds(client, employee)


def test_reassignment_notifies_new_and_previous_assignee(
    client, admin_headers, project, make_task, employee, other_employee
):
    task = make_task(project["id"], title="Patch hosts", assignee_id=employee.id)

    client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": other_employee.id}, headers=admin_headers)

    new_owner = inbox(client, other_employee)["items"]
    old_owner = inbox(client, employee)["items"]
    assert any(n["kind"] == "assigned" and "Patch hosts" in n["message"] for n in new_owner)
    assert any(n["kind"] == "unassigned" and other_employee.full_name in n["message"] for n in old_owner)


def test_unassigning_tells_the_previous_assignee(client, admin_headers, project, make_task, employee):
    task = make_task(project["id"], assignee_id=employee.id)
    client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": None}, headers=admin_headers)
    assert any("unassigned" in n["message"] for n in inbox(client, employee)["items"] if n["kind"] == "unassigned")


# --------------------------------- status changes ---------------------------------
def test_admin_moving_a_task_notifies_its_assignee(client, admin_headers, project, make_task, employee):
    task = make_task(project["id"], title="Review PR", assignee_id=employee.id)

    client.patch(f"/api/tasks/{task['id']}/move", json={"status": "review"}, headers=admin_headers)

    assert any(n["kind"] == "status_changed" and "Review" in n["message"] for n in inbox(client, employee)["items"])


def test_employee_moving_own_task_notifies_admins_not_themselves(
    client, admin, project, make_task, employee, employee_headers
):
    task = make_task(project["id"], title="Fix bug", assignee_id=employee.id)

    client.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}, headers=employee_headers)

    assert "status_changed" in kinds(client, admin)
    assert "status_changed" not in kinds(client, employee)


# -------------------------------------- issues -------------------------------------
def test_issue_assignment_reaches_the_assignee(client, admin_headers, project, make_task, employee):
    make_task(project["id"], assignee_id=employee.id)  # makes them a project member
    client.post(
        f"/api/projects/{project['id']}/issues",
        json={"title": "Disk alert", "assignee_id": employee.id},
        headers=admin_headers,
    )
    item = next(n for n in inbox(client, employee)["items"] if n["kind"] == "issue_assigned")
    assert item["issue_id"] is not None


# ------------------------------ read, unread, privacy ------------------------------
def test_mark_one_and_all_read(client, admin_headers, project, make_task, employee):
    make_task(project["id"], assignee_id=employee.id)
    make_task(project["id"], assignee_id=employee.id)
    headers = login(client, employee)
    first = inbox(client, employee)
    assert first["unread_count"] >= 2

    client.post(f"/api/notifications/{first['items'][0]['id']}/read", headers=headers)
    assert inbox(client, employee)["unread_count"] == first["unread_count"] - 1

    client.post("/api/notifications/read-all", headers=headers)
    after = inbox(client, employee)
    assert after["unread_count"] == 0
    assert all(n["is_read"] for n in after["items"])


def test_people_only_see_their_own_notifications(client, admin_headers, project, make_task, employee, other_employee):
    make_task(project["id"], title="For employee", assignee_id=employee.id)
    mine = inbox(client, employee)["items"]
    theirs = inbox(client, other_employee)["items"]

    assert any("For employee" in n["message"] for n in mine)
    assert not any("For employee" in n["message"] for n in theirs)
    # Marking someone else's notification as read looks like it doesn't exist.
    response = client.post(f"/api/notifications/{mine[0]['id']}/read", headers=login(client, other_employee))
    assert response.status_code == 404
    assert inbox(client, employee)["items"][0]["is_read"] is False


def test_notifications_need_login(client):
    assert client.get("/api/notifications").status_code == 401
