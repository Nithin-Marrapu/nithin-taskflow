"""Comments with @mentions, notifications (the bell) and live updates over WebSockets."""

from datetime import date, timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from tests.conftest import login


def notifications_of(client, headers) -> dict:
    """The bell's data for whoever the headers belong to."""
    return client.get("/api/notifications", headers=headers).json()


# ------------------------------- Notifications --------------------------------
def test_assigning_a_task_notifies_the_employee(client, admin_headers, employee_headers, project, make_task, employee):
    """The assignee gets an "assigned" notification; the admin who assigned it doesn't."""
    make_task(project["id"], title="Build API", assignee_id=employee.id)

    bell = notifications_of(client, employee_headers)
    assert bell["unread_count"] == 1
    assert bell["items"][0]["kind"] == "assigned"
    assert "Build API" in bell["items"][0]["message"]
    assert notifications_of(client, admin_headers)["unread_count"] == 0


def test_employee_progress_notifies_admins(client, admin_headers, employee_headers, project, make_task, employee):
    """When an employee moves a task, admins hear about it."""
    task = make_task(project["id"], title="Build API", assignee_id=employee.id)
    client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=employee_headers)

    bell = notifications_of(client, admin_headers)
    assert bell["items"][0]["kind"] == "status_changed"
    assert "Completed" in bell["items"][0]["message"]


def test_due_soon_and_overdue_reminders_are_sent_once(client, employee_headers, project, make_task, employee, db):
    """Opening the bell creates reminders for tasks due today/tomorrow or overdue, only once each."""
    make_task(project["id"], title="Due tomorrow", assignee_id=employee.id, due_date=str(date.today() + timedelta(1)))
    late = make_task(project["id"], title="Late one", assignee_id=employee.id, due_date=str(date.today()))
    make_task(project["id"], title="Later", assignee_id=employee.id, due_date=str(date.today() + timedelta(10)))
    # Due dates in the past can't be created through the API, so move one back directly.
    from app.models import Task

    db.get(Task, late["id"]).due_date = date.today() - timedelta(days=2)
    db.commit()

    first = notifications_of(client, employee_headers)
    kinds = sorted(n["kind"] for n in first["items"] if n["kind"] in ("due_soon", "overdue"))
    assert kinds == ["due_soon", "overdue"]
    second = notifications_of(client, employee_headers)
    assert len(second["items"]) == len(first["items"])  # no duplicates on the next visit


def test_mark_read_and_mark_all_read(client, employee_headers, project, make_task, employee, other_employee):
    """Read one, then all. Someone else's notification can't be touched (404)."""
    make_task(project["id"], assignee_id=employee.id)
    make_task(project["id"], assignee_id=employee.id)
    items = notifications_of(client, employee_headers)["items"]

    response = client.post(f"/api/notifications/{items[0]['id']}/read", headers=employee_headers)
    assert response.json()["is_read"] is True
    assert notifications_of(client, employee_headers)["unread_count"] == 1

    other_headers = login(client, other_employee)
    assert client.post(f"/api/notifications/{items[1]['id']}/read", headers=other_headers).status_code == 404

    assert client.post("/api/notifications/read-all", headers=employee_headers).json() == {"marked_read": 1}
    assert notifications_of(client, employee_headers)["unread_count"] == 0


# ---------------------------------- Comments ----------------------------------
def test_comment_thread_and_history(client, admin_headers, employee_headers, project, make_task, employee):
    """Both sides can comment; comments come back oldest first and appear in the history."""
    task = make_task(project["id"], assignee_id=employee.id)
    url = f"/api/tasks/{task['id']}/comments"
    client.post(url, json={"body": "Any update?"}, headers=admin_headers)
    client.post(url, json={"body": "  Almost done  "}, headers=employee_headers)

    comments = client.get(url, headers=employee_headers).json()
    assert [c["body"] for c in comments] == ["Any update?", "Almost done"]  # spaces trimmed
    assert comments[1]["author_name"] == employee.full_name
    history = client.get(f"/api/tasks/{task['id']}/activity", headers=admin_headers).json()
    assert any(entry["action"] == "commented" for entry in history)


def test_mentions_notify_people_who_can_open_the_task(
    client, admin_headers, project, make_task, employee, other_employee
):
    """@ravi (the assignee) gets a mention; @priya can't open the task, so she gets nothing."""
    task = make_task(project["id"], assignee_id=employee.id)
    client.post(
        f"/api/tasks/{task['id']}/comments", json={"body": "@ravi and @priya please look"}, headers=admin_headers
    )

    ravi_kinds = [n["kind"] for n in notifications_of(client, login(client, employee))["items"]]
    assert "mention" in ravi_kinds
    assert "comment" not in ravi_kinds  # mentioned already, so no second "commented" notification
    assert notifications_of(client, login(client, other_employee))["unread_count"] == 0


def test_comment_rules(client, admin_headers, employee_headers, project, make_task, other_employee):
    """Empty comments are refused; employees can't read or write on other people's tasks."""
    task = make_task(project["id"], assignee_id=other_employee.id)
    url = f"/api/tasks/{task['id']}/comments"
    assert client.post(url, json={"body": "   "}, headers=admin_headers).status_code == 422
    assert client.get(url, headers=employee_headers).status_code == 404
    assert client.post(url, json={"body": "hi"}, headers=employee_headers).status_code == 404


# -------------------------------- Live updates --------------------------------
def test_live_update_reaches_the_assignee(client, admin_headers, project, make_task, employee):
    """An open WebSocket gets told about a new notification and a changed task straight away."""
    token = login(client, employee)["Authorization"].split()[1]
    with client.websocket_connect(f"/api/ws?token={token}") as socket:
        socket.send_text("ping")
        assert socket.receive_json() == {"type": "pong"}

        task = make_task(project["id"], assignee_id=employee.id)
        events = [socket.receive_json(), socket.receive_json()]
    assert {"type": "notification"} in events
    assert {"type": "task_changed", "task_id": task["id"]} in events


def test_live_updates_need_a_valid_token(client):
    """No token or a fake one: the connection is refused."""
    for url in ("/api/ws", "/api/ws?token=not-a-real-token"):
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(url) as socket:
            socket.receive_json()
