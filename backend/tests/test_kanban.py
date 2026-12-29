"""
Kanban board: four columns, drag-and-drop moves that are saved, filters and permissions.
"""

from tests.conftest import login


def board(client, headers, **params) -> dict[str, list[str]]:
    """Fetch the board and return {status: [card titles top to bottom]}."""
    response = client.get("/api/tasks/board", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return {column["status"]: [t["title"] for t in column["tasks"]] for column in response.json()["columns"]}


def move(client, headers, task_id: int, status: str, before: int | None = None):
    """Drop a card on a column (above `before`, or at the bottom)."""
    return client.patch(
        f"/api/tasks/{task_id}/move", json={"status": status, "before_task_id": before}, headers=headers
    )


# ------------------------------- columns ------------------------------------
def test_board_has_four_columns_in_order(client, admin_headers, project, make_task):
    make_task(project["id"], title="First")
    make_task(project["id"], title="Second")

    response = client.get("/api/tasks/board", params={"project_id": project["id"]}, headers=admin_headers)

    columns = response.json()["columns"]
    assert [c["status"] for c in columns] == ["todo", "in_progress", "review", "completed"]
    assert [c["label"] for c in columns] == ["To Do", "In Progress", "Review", "Completed"]
    # New cards are added at the bottom of their column.
    assert columns[0]["tasks"][0]["title"] == "First"
    assert columns[0]["tasks"][1]["title"] == "Second"


def test_board_of_missing_project_is_404(client, admin_headers):
    assert client.get("/api/tasks/board", params={"project_id": 999}, headers=admin_headers).status_code == 404


# ------------------------------ moving cards ---------------------------------
def test_move_to_another_column_is_saved(client, admin_headers, project, make_task):
    task = make_task(project["id"], title="Fix login")

    response = move(client, admin_headers, task["id"], "review")

    assert response.status_code == 200
    assert response.json()["status"] == "review"
    assert board(client, admin_headers, project_id=project["id"])["review"] == ["Fix login"]
    # The status change is in the task's history.
    history = client.get(f"/api/tasks/{task['id']}/activity", headers=admin_headers).json()
    assert any("Review" in line["message"] for line in history)


def test_reorder_inside_a_column(client, admin_headers, project, make_task):
    a = make_task(project["id"], title="AA")
    make_task(project["id"], title="BB")
    c = make_task(project["id"], title="CC")

    # Drop CC above AA → CC, AA, BB
    assert move(client, admin_headers, c["id"], "todo", before=a["id"]).status_code == 200
    assert board(client, admin_headers, project_id=project["id"])["todo"] == ["CC", "AA", "BB"]

    # Drop CC at the bottom again → AA, BB, CC
    move(client, admin_headers, c["id"], "todo")
    assert board(client, admin_headers, project_id=project["id"])["todo"] == ["AA", "BB", "CC"]


def test_move_into_a_column_above_a_card(client, admin_headers, project, make_task):
    a = make_task(project["id"], title="AA")
    b = make_task(project["id"], title="BB")
    c = make_task(project["id"], title="CC")
    move(client, admin_headers, a["id"], "in_progress")
    move(client, admin_headers, b["id"], "in_progress")

    move(client, admin_headers, c["id"], "in_progress", before=b["id"])

    assert board(client, admin_headers, project_id=project["id"])["in_progress"] == ["AA", "CC", "BB"]


def test_moving_to_completed_sets_completed_at(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    done = move(client, admin_headers, task["id"], "completed").json()
    assert done["completed_at"] is not None
    back = move(client, admin_headers, task["id"], "review").json()
    assert back["completed_at"] is None


def test_before_card_must_be_in_the_target_column(client, admin_headers, project, make_task):
    a = make_task(project["id"], title="AA")
    b = make_task(project["id"], title="BB")  # BB is in To Do, not in Review

    response = move(client, admin_headers, a["id"], "review", before=b["id"])

    assert response.status_code == 422


def test_invalid_status_is_rejected(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    assert move(client, admin_headers, task["id"], "blocked").status_code == 422


# ------------------------------- filters -------------------------------------
def test_filter_by_assignee_and_priority(client, admin_headers, project, make_task, employee, other_employee):
    make_task(project["id"], title="Mine high", assignee_id=employee.id, priority="high")
    make_task(project["id"], title="Mine low", assignee_id=employee.id, priority="low")
    make_task(project["id"], title="Theirs high", assignee_id=other_employee.id, priority="high")

    assert board(client, admin_headers, project_id=project["id"], assignee_id=employee.id)["todo"] == [
        "Mine high",
        "Mine low",
    ]
    assert board(client, admin_headers, project_id=project["id"], priority="high")["todo"] == [
        "Mine high",
        "Theirs high",
    ]
    assert board(client, admin_headers, project_id=project["id"], assignee_id=employee.id, priority="high")["todo"] == [
        "Mine high"
    ]


# ------------------------------ permissions ----------------------------------
def test_employee_board_only_shows_own_tasks(client, project, make_task, employee, other_employee, employee_headers):
    make_task(project["id"], title="Mine", assignee_id=employee.id)
    make_task(project["id"], title="Theirs", assignee_id=other_employee.id)

    # Even when asking for someone else's tasks, an employee only gets their own.
    cards = board(client, employee_headers, project_id=project["id"], assignee_id=other_employee.id)

    assert cards["todo"] == []
    assert board(client, employee_headers, project_id=project["id"])["todo"] == ["Mine"]


def test_employee_can_move_own_card(client, project, make_task, employee, employee_headers):
    task = make_task(project["id"], assignee_id=employee.id)
    response = move(client, employee_headers, task["id"], "in_progress")
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"


def test_employee_cannot_move_someone_elses_card(
    client, admin_headers, project, make_task, other_employee, employee_headers
):
    task = make_task(project["id"], title="Theirs", assignee_id=other_employee.id)

    response = move(client, employee_headers, task["id"], "completed")

    assert response.status_code == 404  # same as viewing: don't reveal the task exists
    assert client.get(f"/api/tasks/{task['id']}", headers=admin_headers).json()["status"] == "todo"


def test_move_needs_login(client, project, make_task):
    task = make_task(project["id"])
    assert client.patch(f"/api/tasks/{task['id']}/move", json={"status": "review"}).status_code == 401


def test_employee_move_notifies_admins(client, admin, project, make_task, employee, employee_headers):
    task = make_task(project["id"], title="Patch hosts", assignee_id=employee.id)

    move(client, employee_headers, task["id"], "review")

    notes = client.get("/api/notifications", headers=login(client, admin)).json()["items"]
    assert any("Patch hosts" in n["message"] and "Review" in n["message"] for n in notes)


def test_editing_status_puts_card_at_bottom_of_new_column(client, admin_headers, project, make_task):
    a = make_task(project["id"], title="AA")
    b = make_task(project["id"], title="BB")
    move(client, admin_headers, a["id"], "review")

    client.patch(f"/api/tasks/{b['id']}", json={"status": "review"}, headers=admin_headers)

    assert board(client, admin_headers, project_id=project["id"])["review"] == ["AA", "BB"]


def test_dashboard_counts_review(client, admin_headers, project, make_task):
    task = make_task(project["id"])
    move(client, admin_headers, task["id"], "review")

    summary = client.get("/api/dashboard", headers=admin_headers).json()

    assert summary["review_tasks"] == 1
    assert summary["pending_tasks"] == 1
    assert summary["total_tasks"] == 1
