"""The AI helper: sentence → task draft, and project summaries (rules engine, plus Ollama fallback)."""

from datetime import date

from app.services import ai_service
from tests.conftest import login

# A fixed Monday, so "Friday" and "tomorrow" always mean the same dates in tests.
MONDAY = date(2030, 1, 7)


class Person:
    """A tiny stand-in for a User row (the parser only needs id and full_name)."""

    def __init__(self, user_id: int, full_name: str) -> None:
        self.id, self.full_name = user_id, full_name


class Proj:
    """A tiny stand-in for a Project row."""

    def __init__(self, project_id: int, name: str) -> None:
        self.id, self.name = project_id, name


TEAM = [Person(1, "Ravi Kumar"), Person(2, "Priya Sharma")]
PROJECTS = [Proj(1, "Website Redesign")]


def parse(text: str):
    """Run the rule-based parser on the fixed Monday."""
    return ai_service.parse_task_text(text, TEAM, PROJECTS, MONDAY)


def test_parser_reads_priority_person_and_weekday():
    result = parse("Build login page, high priority, Ravi, due Friday")
    assert result.title == "Build login page"
    assert result.priority == "high"
    assert result.assignee.full_name == "Ravi Kumar"
    assert result.due_date == date(2030, 1, 11)  # the Friday after Monday the 7th


def test_parser_reads_dates_projects_and_full_names():
    result = parse("Fix checkout bug urgent assign to Priya Sharma by 31/01/2030 in Website Redesign")
    assert (result.title, result.priority) == ("Fix checkout bug", "high")
    assert result.assignee.id == 2 and result.project.id == 1
    assert result.due_date == date(2030, 1, 31)


def test_parser_relative_dates_and_defaults():
    assert parse("write docs tomorrow").due_date == date(2030, 1, 8)
    assert parse("write docs in 2 weeks").due_date == date(2030, 1, 21)
    assert parse("write docs monday").due_date == date(2030, 1, 14)  # "monday" on a Monday = next week
    plain = parse("Call the client")
    assert (plain.priority, plain.due_date, plain.assignee) == ("medium", None, None)
    assert parse("Call client 2020-01-01").due_date is None  # past dates are ignored
    assert parse("due tomorrow, high").title == "New task"  # nothing left for a title


def test_task_draft_endpoint_is_admin_only(client, admin_headers, employee_headers, project, employee):
    """Admins get a filled-in draft with real ids; employees can't use it."""
    body = {"text": f"Write release notes low priority for {employee.full_name.split()[0]} tomorrow"}
    draft = client.post("/api/ai/task-draft", json={**body, "project_id": project["id"]}, headers=admin_headers).json()
    assert draft["assignee_id"] == employee.id
    assert draft["priority"] == "low"
    assert draft["project_id"] == project["id"]
    assert draft["source"] == "rules"
    assert client.post("/api/ai/task-draft", json=body, headers=employee_headers).status_code == 403


def test_ollama_answer_is_used_when_valid_and_ignored_when_broken(client, admin_headers, employee, monkeypatch):
    """With OLLAMA_URL set: a good LLM answer wins, a broken one falls back to the rules."""
    monkeypatch.setattr(ai_service.get_settings(), "ollama_url", "http://fake-ollama:11434")

    llm_answer = '{"title": "Ship the release", "priority": "high", "due_date": null, "assignee": "Ravi"}'
    monkeypatch.setattr(ai_service, "_ask_ollama", lambda prompt, as_json: llm_answer)
    draft = client.post("/api/ai/task-draft", json={"text": "release stuff"}, headers=admin_headers).json()
    assert (draft["title"], draft["priority"], draft["assignee_id"], draft["source"]) == (
        "Ship the release",
        "high",
        employee.id,
        "ollama",
    )

    monkeypatch.setattr(ai_service, "_ask_ollama", lambda prompt, as_json: None)  # Ollama down
    draft = client.post("/api/ai/task-draft", json={"text": "write docs, low"}, headers=admin_headers).json()
    assert (draft["title"], draft["priority"], draft["source"]) == ("Write docs", "low", "rules")


def test_project_summary(client, admin_headers, project, make_task, employee, other_employee):
    """The summary states progress; employees only get it for projects they work on."""
    make_task(project["id"], title="Done task", assignee_id=employee.id, status="completed")
    make_task(project["id"], title="Open task")

    summary = client.get(f"/api/ai/projects/{project['id']}/summary", headers=admin_headers).json()
    assert summary["summary"].startswith(f"{project['name']} is 50% done (1 of 2 tasks).")
    assert any("not assigned" in line for line in summary["highlights"])
    assert summary["source"] == "rules"

    url = f"/api/ai/projects/{project['id']}/summary"
    assert client.get(url, headers=login(client, other_employee)).status_code == 404
    assert client.get(url, headers=login(client, employee)).status_code == 200


def test_draft_guesses_the_project_from_the_persons_work(client, admin_headers, project, make_task, employee):
    """No project in the sentence: use the project where the person has the most open tasks."""
    make_task(project["id"], title="Existing work", assignee_id=employee.id)
    first_name = employee.full_name.split()[0]
    draft = client.post("/api/ai/task-draft", json={"text": f"Check logs, {first_name}"}, headers=admin_headers).json()
    assert draft["project_id"] == project["id"]
    nobody = client.post("/api/ai/task-draft", json={"text": "Check logs"}, headers=admin_headers).json()
    assert nobody["project_id"] is None
