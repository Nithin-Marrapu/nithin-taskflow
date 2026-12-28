"""
Smart assignee suggestions: "who should get this task?"

For a task title (and optionally its project), every active employee gets a score
from four things Kairo already knows, and the top three are suggested with the
reasons in plain words, e.g.

    Rahul Verma  · Best fit
      ✓ 4 similar tasks done   ✓ Job title fits (Linux Administrator)   2 open tasks

    similar tasks done     +3 each (up to 4)   finished tasks whose titles share words with this one
    job title fits         +4                  same keyword rules that route Nutanix alerts
    knows the project      +1 each (up to 3)   tasks they have had in this project
    open tasks             −1.5 each           so busy people aren't buried
    overdue tasks          −2 each

No AI needed: it's fast, the same every time, and easy to explain.
"""

import re

from sqlalchemy import func, select

from app.models import Task, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.suggestion import AssigneeSuggestion
from app.services.base import BaseService
from app.services.infra_service import DEFAULT_TEAM, ROUTING

# Words too common to say two tasks are alike.
STOP_WORDS = {
    "the", "and", "for", "with", "from", "into", "onto", "our", "all", "new", "old", "fix", "add", "update",
    "check", "task", "tasks", "this", "that", "make", "set", "get", "run", "use", "page", "issue", "issues",
    "critical", "warning", "info", "urgent", "asap", "today", "tomorrow", "week",
}  # fmt: skip
# Job-title keywords for ordinary (non-alert) task words.
TITLE_HINTS = [
    (("linux", "patch", "kernel", "ssh", "hardening", "rhel", "ubuntu", "server"), ("linux",)),
    (("automation", "script", "ansible", "terraform", "runbook", "blueprint", "pipeline", "calm"), ("automation",)),
    (("frontend", "react", "ui", "css", "portal", "website", "design", "screen"), ("frontend", "developer", "ui")),
    (("api", "backend", "database", "sql", "python", "fastapi", "service"), ("backend", "developer")),
    (("test", "qa", "regression", "bug"), ("qa", "test")),
    (("network", "vlan", "firewall", "dns", "load balancer"), ("network",)),
]
SIMILAR_TASKS_LIMIT = 300  # how many recent finished tasks to compare against


class SuggestionService(BaseService):
    """Rank employees for a new task and explain why."""

    def suggest_assignees(self, title: str, project_id: int | None = None, limit: int = 3) -> list[AssigneeSuggestion]:
        """The best `limit` people for a task with this title, best first, each with reasons."""
        employees = list(self.db.scalars(select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True))))
        if not employees:
            return []
        words = _keywords(title)
        open_counts, overdue_counts = self._workload()
        similar_done = self._similar_done(words)
        in_project = self._project_experience(project_id)
        wanted_titles = _wanted_job_words(title)

        scored = []
        for person in employees:
            similar = similar_done.get(person.id, 0)
            fits = bool(wanted_titles) and any(w in (person.job_title or "").lower() for w in wanted_titles)
            known = in_project.get(person.id, 0)
            busy, late = open_counts.get(person.id, 0), overdue_counts.get(person.id, 0)
            score = 3 * min(similar, 4) + (4 if fits else 0) + min(known, 3) - 1.5 * busy - 2 * late
            scored.append((score, person, similar, fits, known, busy, late))

        scored.sort(key=lambda row: (-row[0], row[5], row[1].full_name))
        return [
            AssigneeSuggestion(
                user_id=person.id,
                full_name=person.full_name,
                job_title=person.job_title,
                score=round(score, 1),
                open_tasks=busy,
                reasons=_reasons(person, similar, fits, known, busy, late),
                best=index == 0,
            )
            for index, (score, person, similar, fits, known, busy, late) in enumerate(scored[:limit])
        ]

    # -------------------------------- Helpers ---------------------------------
    def _workload(self) -> tuple[dict[int, int], dict[int, int]]:
        """Open tasks and overdue tasks per person."""
        open_rows = self.db.execute(
            select(Task.assignee_id, func.count())
            .where(Task.status != TaskStatus.COMPLETED, Task.assignee_id.is_not(None))
            .group_by(Task.assignee_id)
        ).all()
        overdue_rows = self.db.execute(
            select(Task.assignee_id, func.count())
            .where(
                Task.status != TaskStatus.COMPLETED,
                Task.assignee_id.is_not(None),
                Task.due_date < utcnow().date(),
            )
            .group_by(Task.assignee_id)
        ).all()
        return dict(open_rows), dict(overdue_rows)

    def _similar_done(self, words: set[str]) -> dict[int, int]:
        """How many finished tasks per person share at least one meaningful word with the new title."""
        if not words:
            return {}
        rows = self.db.execute(
            select(Task.assignee_id, Task.title)
            .where(Task.status == TaskStatus.COMPLETED, Task.assignee_id.is_not(None))
            .order_by(Task.completed_at.desc())
            .limit(SIMILAR_TASKS_LIMIT)
        ).all()
        counts: dict[int, int] = {}
        for assignee_id, done_title in rows:
            if words & _keywords(done_title):
                counts[assignee_id] = counts.get(assignee_id, 0) + 1
        return counts

    def _project_experience(self, project_id: int | None) -> dict[int, int]:
        """How many tasks each person has had in this project."""
        if project_id is None:
            return {}
        rows = self.db.execute(
            select(Task.assignee_id, func.count())
            .where(Task.project_id == project_id, Task.assignee_id.is_not(None))
            .group_by(Task.assignee_id)
        ).all()
        return dict(rows)


def _keywords(text: str) -> set[str]:
    """Meaningful lower-case words (3+ letters, not common filler), with a simple plural trim."""
    words = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if len(word) < 3 or word in STOP_WORDS or word.isdigit():
            continue
        words.add(word[:-1] if word.endswith("s") and len(word) > 4 else word)
    return words


def _wanted_job_words(title: str) -> tuple[str, ...]:
    """Job-title words that fit this task: Nutanix alert rules first, then general hints."""
    text = f" {title.lower()} "
    for words, titles in ROUTING:
        if any(w in text for w in words):
            return titles
    for words, titles in TITLE_HINTS:
        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):
            return titles
    return DEFAULT_TEAM if title.lower().startswith(("[critical]", "[warning]", "[info]")) else ()


def _reasons(person: User, similar: int, fits: bool, known: int, busy: int, late: int) -> list[str]:
    """The score explained in a few short phrases, strongest first."""
    reasons = []
    if similar:
        reasons.append(f"{similar} similar task{'s' if similar != 1 else ''} done")
    if fits:
        reasons.append(f"Job title fits ({person.job_title})")
    if known:
        reasons.append(f"Knows this project ({known} task{'s' if known != 1 else ''})")
    reasons.append("No open tasks" if busy == 0 else f"{busy} open task{'s' if busy != 1 else ''}")
    if late:
        reasons.append(f"{late} overdue")
    return reasons
