"""Kairo Assistant: answers from real data, respects permissions, proposes (never performs) changes."""

from datetime import date, timedelta

from app.models import Task
from app.services import assistant_service


def ask(client, headers, text: str) -> dict:
    """Send one question to the assistant and return its JSON answer."""
    response = client.post(
        "/api/assistant/chat", json={"messages": [{"role": "user", "content": text}]}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def due_in(days: int) -> str:
    """A due date N days from today, as the API expects it."""
    return (date.today() + timedelta(days=days)).isoformat()


def test_greeting_explains_what_it_can_do(client, employee_headers):
    answer = ask(client, employee_headers, "hi")
    assert "What's due this week" in answer["reply"]
    assert answer["source"] == "rules"


def test_due_this_week_only_shows_your_own_open_tasks(
    client, employee_headers, project, make_task, employee, other_employee
):
    """Employees only see their tasks; completed and far-away tasks are left out."""
    make_task(project["id"], title="Soon mine", assignee_id=employee.id, due_date=due_in(2))
    make_task(project["id"], title="Later mine", assignee_id=employee.id, due_date=due_in(20))
    make_task(project["id"], title="Soon done", assignee_id=employee.id, due_date=due_in(1), status="completed")
    make_task(project["id"], title="Soon theirs", assignee_id=other_employee.id, due_date=due_in(1))

    answer = ask(client, employee_headers, "What's due this week?")
    assert [t["title"] for t in answer["tasks"]] == ["Soon mine"]
    assert answer["reply"].startswith("1 open task due in the next 7 days")


def test_overdue_and_what_next(client, employee_headers, project, make_task, employee, db):
    """Overdue tasks come first in 'what should I work on next', with a Start button."""
    late = make_task(project["id"], title="Late one", assignee_id=employee.id, priority="low", due_date=due_in(1))
    make_task(project["id"], title="Important", assignee_id=employee.id, priority="high", due_date=due_in(3))
    db.get(Task, late["id"]).due_date = date.today() - timedelta(days=2)
    db.commit()

    overdue = ask(client, employee_headers, "show my overdue tasks")
    assert [t["title"] for t in overdue["tasks"]] == ["Late one"]

    next_up = ask(client, employee_headers, "What should I work on next?")
    assert next_up["reply"].startswith('Start with "Late one" (it\'s overdue)')
    assert next_up["actions"][0] == {
        "kind": "update_status",
        "label": 'Mark "Late one" as In Progress',
        "task_id": late["id"],
        "status": "in_progress",
        "draft": None,
    }


def test_project_summary_by_partial_name(client, admin_headers, project, make_task):
    make_task(project["id"], title="Finished one", status="completed")
    make_task(project["id"], title="Open one")
    short_name = project["name"].split()[0]
    answer = ask(client, admin_headers, f"summarize {short_name}")
    assert f"{project['name']} is 50% done" in answer["reply"]

    missing = ask(client, admin_headers, "summarize Moon Base")
    assert "couldn't find a project" in missing["reply"]


def test_create_task_is_proposed_to_admins_only(client, admin_headers, employee_headers, project, make_task, employee):
    """Admins get a draft to review (nothing saved); employees are told they can't."""
    first_name = employee.full_name.split()[0]
    answer = ask(client, admin_headers, f"Create a task to verify backups, urgent, {first_name}, tomorrow")
    action = answer["actions"][0]
    assert action["kind"] == "create_task"
    assert action["draft"]["title"] == "Verify backups"
    assert action["draft"]["assignee_id"] == employee.id
    assert action["draft"]["priority"] == "high"
    assert client.get("/api/tasks", headers=admin_headers).json()["total"] == 0  # nothing was created

    refused = ask(client, employee_headers, "create a task to fix the printer")
    assert refused["actions"] == []
    assert "Only admins" in refused["reply"]


def test_mark_done_proposes_a_status_change_for_your_task_only(
    client, employee_headers, project, make_task, employee, other_employee
):
    mine = make_task(project["id"], title="Upgrade AOS cluster", assignee_id=employee.id)
    make_task(project["id"], title="Secret project work", assignee_id=other_employee.id)

    answer = ask(client, employee_headers, "mark upgrade aos as done")
    assert answer["actions"][0]["task_id"] == mine["id"]
    assert answer["actions"][0]["status"] == "completed"
    assert client.get(f"/api/tasks/{mine['id']}", headers=employee_headers).json()["status"] == "todo"  # unchanged

    # "upgrade" alone is in two titles, but only one contains "upgrade aos": no need to ask.
    make_task(project["id"], title="Upgrade AHV hypervisor", assignee_id=employee.id)
    assert ask(client, employee_headers, "mark upgrade aos as done")["actions"][0]["task_id"] == mine["id"]
    unclear = ask(client, employee_headers, "complete upgrade")
    assert unclear["reply"] == "Which one do you mean?" and len(unclear["tasks"]) == 2

    hidden = ask(client, employee_headers, "complete secret project work")
    assert hidden["actions"] == [] and "couldn't find" in hidden["reply"]


def test_workload_is_for_admins(client, admin_headers, employee_headers, project, make_task, employee, other_employee):
    make_task(project["id"], assignee_id=employee.id)
    make_task(project["id"], assignee_id=employee.id)
    make_task(project["id"], assignee_id=other_employee.id)
    answer = ask(client, admin_headers, "who has the least work?")
    assert answer["reply"].startswith(f"{other_employee.full_name} has the least open work")
    assert "only available to admins" in ask(client, employee_headers, "show team workload")["reply"]


def test_ollama_tool_calling_and_fallback(client, admin_headers, project, make_task, employee, monkeypatch, db):
    """With Ollama: the model calls a tool, we run it, it answers. If Ollama is down, the rules answer."""
    late = make_task(project["id"], title="Late report", assignee_id=employee.id, due_date=due_in(1))
    db.get(Task, late["id"]).due_date = date.today() - timedelta(days=1)
    db.commit()
    monkeypatch.setattr(assistant_service.get_settings(), "ollama_url", "http://fake-ollama:11434")

    replies = iter(
        [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "find_tasks", "arguments": {"overdue": True}}}],
            },
            {"role": "assistant", "content": "One task is overdue: Late report."},
        ]
    )
    sent = []
    monkeypatch.setattr(assistant_service, "_ollama_chat", lambda chat: sent.append(list(chat)) or next(replies))
    answer = ask(client, admin_headers, "anything late?")
    assert answer == {**answer, "reply": "One task is overdue: Late report.", "source": "ollama"}
    assert [t["title"] for t in answer["tasks"]] == ["Late report"]
    assert sent[1][-1]["role"] == "tool"  # the tool result went back to the model

    monkeypatch.setattr(assistant_service, "_ollama_chat", lambda chat: None)  # Ollama down
    fallback = ask(client, admin_headers, "show overdue tasks")
    assert fallback["source"] == "rules" and fallback["tasks"][0]["title"] == "Late report"


def test_requests_are_validated(client, employee_headers):
    assert client.post("/api/assistant/chat", json={"messages": []}, headers=employee_headers).status_code == 422
    assert client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 401
