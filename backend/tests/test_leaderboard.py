"""Leaderboard tests: scoring, on-time bonus, periods, ranking, badges and access."""

from datetime import date, timedelta

from app.models import Task
from app.models.base import utcnow
from tests.conftest import login

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


def finish(client, admin_headers, task_id):
    """Mark a task completed through the API (sets completed_at to now)."""
    response = client.patch(f"/api/tasks/{task_id}", json={"status": "completed"}, headers=admin_headers)
    assert response.status_code == 200


def board(client, headers, period="month"):
    """Fetch the leaderboard and return its rows keyed by name."""
    body = client.get(f"/api/leaderboard?period={period}", headers=headers).json()
    return {row["full_name"]: row for row in body["entries"]}


def test_points_follow_priority(client, admin_headers, project, make_task, employee):
    """High = 3, medium = 2, low = 1 point (no due date, so no bonus)."""
    for priority in ("high", "medium", "low"):
        task = make_task(project["id"], title=f"{priority} task", priority=priority, assignee_id=employee.id)
        finish(client, admin_headers, task["id"])

    row = board(client, admin_headers)[employee.full_name]
    assert row["points"] == 6
    assert row["completed"] == 3


def test_on_time_bonus(client, admin_headers, project, make_task, employee, db):
    """Finishing on or before the due date earns +1; finishing late doesn't."""
    on_time = make_task(project["id"], title="On time", priority="low", assignee_id=employee.id, due_date=TOMORROW)
    late = make_task(project["id"], title="Late", priority="low", assignee_id=employee.id, due_date=TOMORROW)
    finish(client, admin_headers, on_time["id"])
    finish(client, admin_headers, late["id"])
    # Pretend the second task was due last week, so it was finished late.
    db.get(Task, late["id"]).due_date = date.today() - timedelta(days=7)
    db.commit()

    row = board(client, admin_headers)[employee.full_name]
    assert row["points"] == 1 + 1 + 1  # two low tasks + one on-time bonus
    assert row["on_time"] == 1
    assert row["on_time_rate"] == 50


def test_unfinished_tasks_score_nothing(client, admin_headers, project, make_task, employee):
    make_task(project["id"], priority="high", assignee_id=employee.id, status="in_progress")
    assert board(client, admin_headers)[employee.full_name]["points"] == 0


def test_period_filter(client, admin_headers, project, make_task, employee, db):
    """A task finished 20 days ago counts this month but not this week."""
    task = make_task(project["id"], priority="high", assignee_id=employee.id)
    finish(client, admin_headers, task["id"])
    db.get(Task, task["id"]).completed_at = utcnow() - timedelta(days=20)
    db.commit()

    assert board(client, admin_headers, "week")[employee.full_name]["points"] == 0
    assert board(client, admin_headers, "month")[employee.full_name]["points"] == 3
    assert board(client, admin_headers, "all")[employee.full_name]["points"] == 3


def test_ranking_and_shared_ranks(client, admin_headers, project, make_task, make_user):
    """Most points first; equal scores share a rank (1, 2, 2)."""
    leader, second, third = make_user("Leader"), make_user("Second"), make_user("Third")
    for person, priorities in ((leader, ["high", "high"]), (second, ["high"]), (third, ["high"])):
        for priority in priorities:
            finish(client, admin_headers, make_task(project["id"], priority=priority, assignee_id=person.id)["id"])

    entries = client.get("/api/leaderboard", headers=admin_headers).json()["entries"]
    assert [(e["full_name"], e["rank"]) for e in entries] == [("Leader", 1), ("Second", 2), ("Third", 2)]


def test_badges(client, admin_headers, project, make_task, employee):
    """Two high-priority tasks finished on time → top performer, always on time, high-priority hero."""
    for _ in range(2):
        task = make_task(project["id"], priority="high", assignee_id=employee.id, due_date=TOMORROW)
        finish(client, admin_headers, task["id"])

    badges = board(client, admin_headers)[employee.full_name]["badges"]
    assert set(badges) == {"top_performer", "always_on_time", "high_priority_hero"}


def test_everyone_listed_even_with_zero_points_but_not_deactivated(client, admin_headers, employee, make_user):
    make_user("Left Company", active=False)
    names = list(board(client, admin_headers))
    assert names == [employee.full_name]


def test_empty_team_gives_empty_leaderboard(client, admin_headers):
    body = client.get("/api/leaderboard", headers=admin_headers).json()
    assert body["entries"] == []
    assert body["points_per_priority"] == {"high": 3, "medium": 2, "low": 1}


def test_employees_can_see_the_leaderboard(client, employee, other_employee):
    response = client.get("/api/leaderboard", headers=login(client, employee))
    assert response.status_code == 200
    assert len(response.json()["entries"]) == 2


def test_invalid_period_and_missing_login(client, admin_headers):
    assert client.get("/api/leaderboard?period=year", headers=admin_headers).status_code == 422
    assert client.get("/api/leaderboard").status_code == 401


def test_project_filter_only_counts_that_projects_tasks(client, admin_headers, project, make_task, employee):
    """With project_id, tasks from other projects don't add points."""
    other = client.post("/api/projects", json={"name": "Mobile App"}, headers=admin_headers).json()
    finish(client, admin_headers, make_task(project["id"], priority="high", assignee_id=employee.id)["id"])
    finish(client, admin_headers, make_task(other["id"], priority="low", assignee_id=employee.id)["id"])

    body = client.get(f"/api/leaderboard?project_id={other['id']}", headers=admin_headers).json()
    row = {r["full_name"]: r for r in body["entries"]}[employee.full_name]
    assert row["points"] == 1  # only the low-priority task in "Mobile App"
    assert body["project_id"] == other["id"]

    assert client.get("/api/leaderboard?project_id=9999", headers=admin_headers).status_code == 404


def test_job_title_filter_and_options(client, admin_headers, employee, other_employee, db):
    """job_title ranks only people with that title (any case); job_titles lists every title for the dropdown."""
    employee.job_title = "Backend Developer"
    other_employee.job_title = "Designer"
    db.commit()

    body = client.get("/api/leaderboard?job_title=backend developer", headers=admin_headers).json()
    assert [r["full_name"] for r in body["entries"]] == [employee.full_name]
    assert body["job_titles"] == ["Backend Developer", "Designer"]
