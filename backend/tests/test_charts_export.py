"""Chart data (weekly trend, burndown) and CSV exports."""

import csv
import io
from datetime import date, timedelta

from app.models import Task
from app.models.base import utcnow
from tests.conftest import login


def backdate(db, task_id: int, created_days_ago: int, completed_days_ago: int | None = None) -> None:
    """Move a task's created/completed time into the past (the API always uses 'now')."""
    task = db.get(Task, task_id)
    task.created_at = utcnow() - timedelta(days=created_days_ago)
    if completed_days_ago is not None:
        task.completed_at = utcnow() - timedelta(days=completed_days_ago)
    db.commit()


def test_weekly_trend_counts_created_and_completed(client, admin_headers, project, make_task, db):
    """Each week shows how many tasks were created and completed in it."""
    old = make_task(project["id"], status="completed")
    backdate(db, old["id"], created_days_ago=14, completed_days_ago=0)
    make_task(project["id"])

    weeks = client.get("/api/dashboard/trends?weeks=4", headers=admin_headers).json()
    assert len(weeks) == 4
    assert date.fromisoformat(weeks[-1]["week_start"]).weekday() == 0  # weeks start on Monday
    assert weeks[-1]["created"] == 1 and weeks[-1]["completed"] == 1
    assert sum(w["created"] for w in weeks) == 2


def test_burndown_and_ideal_line(client, admin_headers, project, make_task, db):
    """Remaining goes down as tasks complete; the ideal line ends at the deadline."""
    first = make_task(project["id"], status="completed")
    second = make_task(project["id"])
    backdate(db, first["id"], created_days_ago=10, completed_days_ago=2)
    backdate(db, second["id"], created_days_ago=10)
    deadline = date.today() + timedelta(days=10)
    client.patch(f"/api/projects/{project['id']}", json={"deadline": str(deadline)}, headers=admin_headers)

    chart = client.get(f"/api/projects/{project['id']}/burndown?days=14", headers=admin_headers).json()
    points = chart["points"]
    assert len(points) == 14
    assert points[0]["remaining"] == 0  # nothing created yet 13 days ago
    assert points[-4]["remaining"] == 2 and points[-1]["remaining"] == 1
    assert points[-1]["completed"] == 1
    assert points[0]["ideal"] == 0 and chart["deadline"] == str(deadline)


def test_burndown_is_hidden_from_employees_outside_the_project(client, project, other_employee):
    response = client.get(f"/api/projects/{project['id']}/burndown", headers=login(client, other_employee))
    assert response.status_code == 404


def read_csv(response) -> list[list[str]]:
    """Parse a CSV download (dropping the Excel BOM)."""
    return list(csv.reader(io.StringIO(response.text.lstrip("\ufeff"))))


def test_tasks_csv_follows_filters_and_permissions(client, admin_headers, project, make_task, employee):
    """The export has the same rows as the list, and employees only get their own tasks."""
    make_task(project["id"], title="High one", priority="high", assignee_id=employee.id)
    make_task(project["id"], title="=HYPERLINK(evil)", priority="low")

    response = client.get("/api/tasks/export.csv?priority=high", headers=admin_headers)
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    rows = read_csv(response)
    assert rows[0][:3] == ["ID", "Title", "Project"]
    assert [row[1] for row in rows[1:]] == ["High one"]

    all_rows = read_csv(client.get("/api/tasks/export.csv", headers=admin_headers))
    assert "'=HYPERLINK(evil)" in [row[1] for row in all_rows]  # formula neutralised

    mine = read_csv(client.get("/api/tasks/export.csv", headers=login(client, employee)))
    assert [row[1] for row in mine[1:]] == ["High one"]


def test_leaderboard_csv(client, admin_headers, project, make_task, employee):
    task = make_task(project["id"], priority="high", assignee_id=employee.id)
    client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=admin_headers)

    rows = read_csv(client.get("/api/leaderboard/export.csv?period=all", headers=admin_headers))
    assert rows[0][0] == "Rank"
    assert rows[1][1] == employee.full_name and rows[1][3] == "3"
