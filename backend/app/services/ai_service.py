"""
The AI helper: turn a sentence into a task, and write a project status summary.

Two engines:
    1. Rules (always on): regular expressions find the priority, due date,
       person and project in the sentence. Fast, free, works offline.
    2. Ollama (optional): a local LLM such as Llama 3.2 reads the sentence.
       Turned on by setting OLLAMA_URL. If it is slow, down or answers
       nonsense, we quietly fall back to the rules, so the feature never breaks.

Everything the LLM returns is checked against real data (the person must be a
real active employee, the date must not be in the past...), and nothing is
saved: the frontend shows the result in the normal task form for a human to
confirm. The AI suggests, people decide.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.request import Request, urlopen

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.models import Project, Task, TaskPriority, TaskStatus, User, UserRole
from app.schemas.ai import AiSource, ProjectSummary, TaskDraft
from app.services.base import BaseService
from app.services.project_service import ProjectService

logger = logging.getLogger("taskflow.ai")

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# Words that set the priority. Checked in this order, so "urgent" wins over "low".
PRIORITY_WORDS = [
    (TaskPriority.HIGH, r"urgent|asap|critical|high"),
    (TaskPriority.LOW, r"low"),
    (TaskPriority.MEDIUM, r"medium|normal"),
]

# Optional little words before a date: "due Friday", "by 31/12/2026", "before tomorrow".
DATE_LEAD = r"(?:\b(?:due|by|on|before|deadline)\s+)?"


@dataclass
class _Parsed:
    """What the rules found in the sentence (before it becomes a TaskDraft)."""

    title: str
    priority: TaskPriority
    due_date: date | None
    assignee: User | None
    project: Project | None


class AiService(BaseService):
    """Sentence → task draft, and project → written summary."""

    # ------------------------------ Task drafts -------------------------------
    def draft_task(self, text: str, project_id: int | None = None, today: date | None = None) -> TaskDraft:
        """Read a plain-English sentence and fill in a task (not saved)."""
        today = today or date.today()
        employees = self._active_employees()
        projects = list(self.db.scalars(select(Project).order_by(Project.name)))
        chosen_project = ProjectService(self.db).get(project_id) if project_id else None

        parsed = parse_task_text(text, employees, projects, today)
        source: AiSource = "rules"
        if get_settings().ollama_url:
            llm_result = self._draft_with_llm(text, employees, today)
            if llm_result:
                parsed = _merge(parsed, llm_result, employees)
                source = "ollama"

        # No project named? Guess the one this person is busiest in (they can change it in the form).
        project = chosen_project or parsed.project or self._busiest_project(parsed.assignee)
        return TaskDraft(
            title=parsed.title,
            priority=parsed.priority,
            due_date=parsed.due_date,
            assignee_id=parsed.assignee.id if parsed.assignee else None,
            assignee_name=parsed.assignee.full_name if parsed.assignee else None,
            project_id=project.id if project else None,
            project_name=project.name if project else None,
            source=source,
        )

    # ---------------------------- Project summary -----------------------------
    def summarize_project(self, project_id: int, viewer: User, today: date | None = None) -> ProjectSummary:
        """A short status update for a project (employees: based on their own tasks, like the project page)."""
        today = today or date.today()
        project_service = ProjectService(self.db)
        project = project_service.get(project_id)
        if not project_service.can_view(project_id, viewer):
            raise NotFoundError(f"Project {project_id} not found")  # same answer as the project page

        tasks = self._project_tasks(project_id, viewer)
        highlights = project_facts(project, tasks, today)
        summary, source = " ".join(highlights[:3]), "rules"

        if get_settings().ollama_url and tasks:
            written = self._summary_with_llm(project.name, highlights)
            if written:
                summary, source = written, "ollama"
        return ProjectSummary(project_id=project.id, summary=summary, highlights=highlights, source=source)

    # -------------------------------- Helpers ---------------------------------
    def _active_employees(self) -> list[User]:
        """People a task can be assigned to."""
        query = select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True)).order_by(User.full_name)
        return list(self.db.scalars(query))

    def _busiest_project(self, person: User | None) -> Project | None:
        """The project where this person has the most open tasks (None if no person or no tasks)."""
        if person is None:
            return None
        project_id = self.db.scalar(
            select(Task.project_id)
            .where(Task.assignee_id == person.id, Task.status != TaskStatus.COMPLETED)
            .group_by(Task.project_id)
            .order_by(func.count(Task.id).desc(), Task.project_id)
            .limit(1)
        )
        return self.db.get(Project, project_id) if project_id else None

    def _project_tasks(self, project_id: int, viewer: User) -> list[Task]:
        """The project's tasks the viewer may see."""
        query = select(Task).where(Task.project_id == project_id)
        if not viewer.is_admin:
            query = query.where(Task.assignee_id == viewer.id)
        return list(self.db.scalars(query))

    def _draft_with_llm(self, text: str, employees: list[User], today: date) -> dict | None:
        """Ask the local LLM to read the sentence. Returns its JSON answer, or None on any problem."""
        names = ", ".join(e.full_name for e in employees) or "nobody"
        prompt = (
            "Extract a task from the sentence. Reply with JSON only, keys: "
            '"title" (short, imperative), "priority" ("low", "medium" or "high"), '
            '"due_date" ("YYYY-MM-DD" or null), "assignee" (one of the team names or null).\n'
            f"Today is {today.isoformat()} ({WEEKDAYS[today.weekday()]}). Team: {names}.\n"
            f"Sentence: {text}"
        )
        answer = _ask_ollama(prompt, as_json=True)
        try:
            return json.loads(answer) if answer else None
        except json.JSONDecodeError:
            logger.warning("Ollama returned invalid JSON, using rules instead")
            return None

    def _summary_with_llm(self, project_name: str, facts: list[str]) -> str | None:
        """Ask the local LLM to turn the facts into 2-3 friendly sentences."""
        prompt = (
            f"Write a 2-3 sentence status update for the project '{project_name}' for a team lead. "
            "Use ONLY these facts, do not invent anything, no bullet points:\n- " + "\n- ".join(facts)
        )
        answer = _ask_ollama(prompt, as_json=False)
        return answer.strip()[:600] if answer and answer.strip() else None


# ---------------------------------------------------------------------------
# Rule-based parser (pure functions: easy to test, no database needed)
# ---------------------------------------------------------------------------
def parse_task_text(text: str, employees: list[User], projects: list[Project], today: date) -> _Parsed:
    """
    Find priority, due date, person and project in a sentence. Whatever is left is the title.

    "Fix login bug, high priority, assign to Ravi, due Friday"
        → title "Fix login bug", priority high, assignee Ravi, due next Friday
    """
    rest = f" {text.strip()} "
    priority, rest = _find_priority(rest)
    due_date, rest = _find_due_date(rest, today)
    assignee, rest = _find_person(rest, employees)
    project, rest = _find_project(rest, projects)
    return _Parsed(title=_clean_title(rest), priority=priority, due_date=due_date, assignee=assignee, project=project)


def _find_priority(text: str) -> tuple[TaskPriority, str]:
    """Return the priority mentioned (default medium) and the text without it."""
    for priority, words in PRIORITY_WORDS:
        pattern = rf"\b(?:(?:{words})(?:\s+priority)?|priority\s*(?::|is)?\s*(?:{words}))\b"
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return priority, _cut(text, match)
    return TaskPriority.MEDIUM, text


def _find_due_date(text: str, today: date) -> tuple[date | None, str]:
    """Return the due date mentioned (or None) and the text without it. Past dates are ignored."""
    finders = [_iso_date, _day_month_year, _relative_day, _in_n_days, _next_week, _weekday]
    for finder in finders:
        found = finder(text, today)
        if found:
            due, match = found
            return (due if due >= today else None), _cut(text, match)
    return None, text


def _iso_date(text: str, _today: date):
    """2026-12-31"""
    match = re.search(DATE_LEAD + r"\b(\d{4})-(\d{2})-(\d{2})\b", text, flags=re.IGNORECASE)
    return _safe_date(match, lambda m: date(int(m[1]), int(m[2]), int(m[3])))


def _day_month_year(text: str, _today: date):
    """31/12/2026 or 31-12-2026 (day first, as written in India)."""
    match = re.search(DATE_LEAD + r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", text, flags=re.IGNORECASE)
    return _safe_date(match, lambda m: date(int(m[3]), int(m[2]), int(m[1])))


def _relative_day(text: str, today: date):
    """today / tonight / tomorrow"""
    match = re.search(DATE_LEAD + r"\b(today|tonight|tomorrow)\b", text, flags=re.IGNORECASE)
    if not match:
        return None
    return (today + timedelta(days=1) if match[1].lower() == "tomorrow" else today), match


def _in_n_days(text: str, today: date):
    """in 3 days / in 2 weeks"""
    match = re.search(DATE_LEAD + r"\bin\s+(\d{1,3})\s+(day|days|week|weeks)\b", text, flags=re.IGNORECASE)
    if not match:
        return None
    days = int(match[1]) * (7 if match[2].lower().startswith("week") else 1)
    return today + timedelta(days=days), match


def _next_week(text: str, today: date):
    """next week (= same weekday next week) / end of week (= this Friday)"""
    match = re.search(DATE_LEAD + r"\b(next week|end of (?:the )?week)\b", text, flags=re.IGNORECASE)
    if not match:
        return None
    if match[1].lower() == "next week":
        return today + timedelta(days=7), match
    return today + timedelta(days=(4 - today.weekday()) % 7), match  # Friday (weekday 4)


def _weekday(text: str, today: date):
    """friday / fri / next monday → the next such day after today."""
    names = "|".join(f"{day}|{day[:3]}" for day in WEEKDAYS)
    match = re.search(DATE_LEAD + rf"\b(?:next\s+)?({names})\b", text, flags=re.IGNORECASE)
    if not match:
        return None
    target = next(i for i, day in enumerate(WEEKDAYS) if day.startswith(match[1].lower()[:3]))
    days_ahead = (target - today.weekday()) % 7 or 7  # "friday" on a Friday means next Friday
    return today + timedelta(days=days_ahead), match


def _safe_date(match, build):
    """Build a date from a regex match; None if there was no match or the date doesn't exist (31/02)."""
    if not match:
        return None
    try:
        return build(match), match
    except ValueError:
        return None


def _find_person(text: str, employees: list[User]) -> tuple[User | None, str]:
    """Find an employee by full name or first name ("Ravi", "@ravi", "assign to Ravi Kumar")."""
    lead = r"(?:\b(?:assign(?:ed)?\s+to|for|to)\s+|@)?"
    # Full names first, so "Ravi Kumar" removes both words.
    for employee in sorted(employees, key=lambda e: -len(e.full_name)):
        for name in (employee.full_name, employee.full_name.split()[0]):
            match = re.search(lead + rf"\b{re.escape(name)}\b", text, flags=re.IGNORECASE)
            if match:
                return employee, _cut(text, match)
    return None, text


def _find_project(text: str, projects: list[Project]) -> tuple[Project | None, str]:
    """Find a project mentioned by name ("in Website Redesign")."""
    for project in sorted(projects, key=lambda p: -len(p.name)):
        match = re.search(rf"(?:\b(?:in|for|under)\s+)?\b{re.escape(project.name)}\b", text, flags=re.IGNORECASE)
        if match:
            return project, _cut(text, match)
    return None, text


def _clean_title(text: str) -> str:
    """Tidy what's left into a title: drop filler words and stray punctuation, capitalise."""
    text = re.sub(r"\b(?:task|todo|please|priority|due|assign(?:ed)?(?:\s+to)?)\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*[,;]\s*(?=[,;]|$)", "", text)  # empty list items: "a, , b," → "a, b"
    text = re.sub(r"\s+", " ", text).strip(" ,.;:-")
    text = re.sub(r"\s*,\s*", ", ", text)
    return (text[:1].upper() + text[1:])[:200] if text else "New task"


def _cut(text: str, match: re.Match) -> str:
    """Remove the matched words from the text (leaving a space so words don't glue together)."""
    return f"{text[: match.start()]} {text[match.end() :]}"


# ---------------------------------------------------------------------------
# Merging an LLM answer with the rules (the LLM wins only where it makes sense)
# ---------------------------------------------------------------------------
def _merge(rules: _Parsed, llm: dict, employees: list[User]) -> _Parsed:
    """Take the LLM's values when they pass our checks, otherwise keep what the rules found."""
    title = str(llm.get("title") or "").strip()[:200] or rules.title
    try:
        priority = TaskPriority(str(llm.get("priority", "")).lower())
    except ValueError:
        priority = rules.priority
    due_date = rules.due_date
    try:
        if llm.get("due_date"):
            candidate = date.fromisoformat(str(llm["due_date"]))
            due_date = candidate if candidate >= date.today() else due_date
    except ValueError:
        pass
    assignee = rules.assignee
    if llm.get("assignee"):
        wanted = str(llm["assignee"]).lower()
        assignee = next(
            (e for e in employees if wanted in (e.full_name.lower(), e.full_name.split()[0].lower())), assignee
        )
    return _Parsed(title=title, priority=priority, due_date=due_date, assignee=assignee, project=rules.project)


def _ask_ollama(prompt: str, as_json: bool) -> str | None:
    """Send a prompt to Ollama's /api/generate. Returns the text answer, or None if anything goes wrong."""
    settings = get_settings()
    payload = {"model": settings.ollama_model, "prompt": prompt, "stream": False}
    if as_json:
        payload["format"] = "json"  # ask Ollama to answer with valid JSON
    request = Request(
        f"{settings.ollama_url.rstrip('/')}/api/generate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=settings.ollama_timeout_seconds) as response:  # noqa: S310 (URL comes from our own config)
            return json.loads(response.read()).get("response")
    except Exception as error:  # network down, timeout, model missing... never break the feature
        logger.warning("Ollama unavailable (%s), using rules instead", error)
        return None


# ---------------------------------------------------------------------------
# Project facts (used by the summary, with or without an LLM)
# ---------------------------------------------------------------------------
def project_facts(project: Project, tasks: list[Task], today: date) -> list[str]:
    """Plain sentences about how a project is doing, most important first."""
    if not tasks:
        return [f"{project.name} has no tasks yet."]

    done = [t for t in tasks if t.status == TaskStatus.COMPLETED]
    open_tasks = [t for t in tasks if t.status != TaskStatus.COMPLETED]
    overdue = [t for t in open_tasks if t.due_date and t.due_date < today]
    due_soon = [t for t in open_tasks if t.due_date and today <= t.due_date <= today + timedelta(days=3)]
    unassigned = [t for t in open_tasks if t.assignee_id is None]
    percent = round(len(done) * 100 / len(tasks))

    facts = [f"{project.name} is {percent}% done ({len(done)} of {len(tasks)} {_plural(len(tasks), 'task')})."]
    if overdue:
        facts.append(f"{len(overdue)} {_plural(len(overdue), 'task')} overdue: {_titles(overdue)}.")
    else:
        facts.append("Nothing is overdue.")
    if due_soon:
        facts.append(f"{len(due_soon)} due in the next 3 days: {_titles(due_soon)}.")
    if unassigned:
        facts.append(f"{len(unassigned)} open {_plural(len(unassigned), 'task')} not assigned to anyone yet.")
    in_progress = sum(1 for t in open_tasks if t.status == TaskStatus.IN_PROGRESS)
    facts.append(f"{in_progress} in progress, {len(open_tasks) - in_progress} still to do.")
    top = _top_contributor(done)
    if top:
        facts.append(f"Most completed: {top}.")
    if project.deadline:
        days_left = (project.deadline - today).days
        when = f"in {days_left} days" if days_left >= 0 else f"{-days_left} days ago"
        facts.append(f"Project deadline {project.deadline.strftime('%d %b %Y')} ({when}).")
    return facts


def _top_contributor(done: list[Task]) -> str | None:
    """Name of the person who completed the most tasks, with their count."""
    counts: dict[str, int] = {}
    for task in done:
        if task.assignee:
            counts[task.assignee.full_name] = counts.get(task.assignee.full_name, 0) + 1
    if not counts:
        return None
    name, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return f"{name} ({count})"


def _titles(tasks: list[Task], limit: int = 3) -> str:
    """'A, B, C and 2 more'"""
    names = [f'"{t.title}"' for t in tasks[:limit]]
    extra = len(tasks) - limit
    return ", ".join(names) + (f" and {extra} more" if extra > 0 else "")


def _plural(count: int, word: str) -> str:
    """task / tasks"""
    return word if count == 1 else f"{word}s"
