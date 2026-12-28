"""
The morning brief: today's standup summary in one click.

Admins get the team view:
    🔴 Nutanix       open alerts, critical ones listed with who owns them
    ⏰ Overdue        the most overdue tasks and who has them
    📅 Due today
    ✅ Done in the last 24 hours
    ⚖️ Team load      who is overloaded and who has room
    🚩 Projects at risk  deadline within 7 days and under 70% done

Employees get their own day: overdue, due today, in progress, what to start next,
and alerts assigned to them.

Everything comes from the database with plain rules, so it is always right and
always works. If Ollama is set up, it rewrites only the opening lines in a
friendlier voice, using the same facts (never adding new ones).
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models import AlertSeverity, AlertState, InfraAlert, Project, ProjectStatus, Task, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.brief import BriefItem, BriefOut, BriefSection
from app.services.ai_service import _ask_ollama
from app.services.base import BaseService

OVERLOADED_OPEN = 5  # this many open tasks (or 2+ overdue) counts as overloaded
HAS_ROOM_OPEN = 1  # this many or fewer open tasks counts as having room
LIST_LIMIT = 5  # longest list in one section
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


@dataclass
class _Section:
    """A section being built: heading, icon and lines (each may link to a task)."""

    title: str
    icon: str
    items: list[BriefItem] = field(default_factory=list)

    def add(self, text: str, task_id: int | None = None) -> None:
        """Add one line."""
        self.items.append(BriefItem(text=text, task_id=task_id))


class BriefService(BaseService):
    """Build the morning brief for the person asking."""

    def brief(self, viewer: User, today: date | None = None) -> BriefOut:
        """The team brief for admins, a personal one for employees."""
        today = today or date.today()
        if viewer.is_admin:
            headline, sections = self._team_brief(today)
        else:
            headline, sections = self._personal_brief(viewer, today)
        greeting = f"Good morning, {viewer.full_name.split()[0]}."
        intro, source = headline, "rules"
        if get_settings().ollama_url:
            written = _friendly_intro(greeting, headline, sections)
            if written:
                intro, source = written, "ollama"
        out_sections = [BriefSection(title=s.title, icon=s.icon, items=s.items) for s in sections if s.items]
        return BriefOut(
            greeting=greeting,
            headline=intro,
            sections=out_sections,
            text=_as_text(greeting, intro, out_sections, today),
            source=source,
            generated_at=utcnow(),
            scope="team" if viewer.is_admin else "personal",
        )

    # ------------------------------- team view -------------------------------
    def _team_brief(self, today: date) -> tuple[str, list[_Section]]:
        """Facts for the whole team."""
        open_tasks = self._open_tasks()
        overdue = sorted((t for t in open_tasks if t.due_date and t.due_date < today), key=lambda t: t.due_date)
        due_today = [t for t in open_tasks if t.due_date == today]
        alerts = list(
            self.db.scalars(
                select(InfraAlert)
                .options(selectinload(InfraAlert.task).selectinload(Task.assignee))
                .where(InfraAlert.state == AlertState.OPEN)
            )
        )
        critical = [a for a in alerts if a.severity == AlertSeverity.CRITICAL]

        nutanix = _Section("Nutanix", "🔴")
        if alerts:
            others = len(alerts) - len(critical)
            count = f"{len(alerts)} open {_plural(len(alerts), 'alert')}"
            nutanix.add(f"{count}: {len(critical)} critical, {others} other.")
            for alert in critical[:LIST_LIMIT]:
                owner = alert.task.assignee.full_name if alert.task and alert.task.assignee else "unassigned"
                nutanix.add(f"{alert.title} ({alert.entity or 'cluster'}) → {owner}", alert.task_id)

        late = _Section("Overdue", "⏰")
        for task in overdue[:LIST_LIMIT]:
            days = (today - task.due_date).days
            late.add(f"{task.title} · {_owner(task)} · {days} {_plural(days, 'day')} late", task.id)
        if len(overdue) > LIST_LIMIT:
            late.add(f"…and {len(overdue) - LIST_LIMIT} more.")

        due = _Section("Due today", "📅")
        for task in sorted(due_today, key=lambda t: PRIORITY_RANK[t.priority.value])[:LIST_LIMIT]:
            due.add(f"{task.title} · {_owner(task)}", task.id)

        done = _Section("Done in the last 24 hours", "✅")
        finished = self._finished_since(utcnow() - timedelta(hours=24))
        if finished:
            by_person: dict[str, int] = {}
            for task in finished:
                by_person[_owner(task)] = by_person.get(_owner(task), 0) + 1
            leaders = ", ".join(f"{name} {count}" for name, count in sorted(by_person.items(), key=lambda kv: -kv[1]))
            done.add(f"{len(finished)} {_plural(len(finished), 'task')} completed ({leaders}).")

        load = _Section("Team load", "⚖️")
        for line in self._team_load(open_tasks, today):
            load.add(line)

        risk = _Section("Projects at risk", "🚩")
        for line, _project_id in self._projects_at_risk(today):
            risk.add(line)

        headline = (
            f"{len(critical)} critical {_plural(len(critical), 'alert')}, "
            f"{len(overdue)} overdue {_plural(len(overdue), 'task')} and {len(due_today)} due today."
        )
        return headline, [nutanix, late, due, done, load, risk]

    # ----------------------------- personal view -----------------------------
    def _personal_brief(self, viewer: User, today: date) -> tuple[str, list[_Section]]:
        """Facts for one employee about their own tasks."""
        mine = [t for t in self._open_tasks() if t.assignee_id == viewer.id]
        overdue = sorted((t for t in mine if t.due_date and t.due_date < today), key=lambda t: t.due_date)
        due_today = [t for t in mine if t.due_date == today]
        doing = [t for t in mine if t.status == TaskStatus.IN_PROGRESS]
        alert_task_ids = set(self.db.scalars(select(InfraAlert.task_id).where(InfraAlert.state == AlertState.OPEN)))
        my_alerts = [t for t in mine if t.id in alert_task_ids]

        late = _Section("Overdue", "⏰")
        for task in overdue[:LIST_LIMIT]:
            days = (today - task.due_date).days
            late.add(f"{task.title} · {days} {_plural(days, 'day')} late", task.id)
        due = _Section("Due today", "📅")
        for task in due_today[:LIST_LIMIT]:
            due.add(task.title, task.id)
        nutanix = _Section("Nutanix alerts for you", "🔴")
        for task in my_alerts[:LIST_LIMIT]:
            nutanix.add(task.title, task.id)
        progress = _Section("In progress", "🔄")
        for task in doing[:LIST_LIMIT]:
            progress.add(task.title, task.id)
        nxt = _Section("Start next", "👉")
        todo = [t for t in mine if t.status == TaskStatus.TODO]
        todo.sort(key=lambda t: (PRIORITY_RANK[t.priority.value], t.due_date or date.max))
        if todo:
            pick = todo[0]
            when = f", due {pick.due_date.strftime('%d %b')}" if pick.due_date else ""
            nxt.add(f"{pick.title} ({pick.priority.value} priority{when})", pick.id)

        if not mine:
            headline = "You have no open tasks. Nice work!"
        else:
            headline = (
                f"You have {len(mine)} open {_plural(len(mine), 'task')}: "
                f"{len(overdue)} overdue and {len(due_today)} due today."
            )
        return headline, [nutanix, late, due, progress, nxt]

    # -------------------------------- queries --------------------------------
    def _open_tasks(self) -> list[Task]:
        """Every unfinished task, with its assignee loaded."""
        return list(
            self.db.scalars(
                select(Task).options(selectinload(Task.assignee)).where(Task.status != TaskStatus.COMPLETED)
            )
        )

    def _finished_since(self, since) -> list[Task]:
        """Tasks completed since a moment in time."""
        return list(
            self.db.scalars(
                select(Task)
                .options(selectinload(Task.assignee))
                .where(Task.status == TaskStatus.COMPLETED, Task.completed_at >= since)
            )
        )

    def _team_load(self, open_tasks: list[Task], today: date) -> list[str]:
        """Who is overloaded and who has room, from open and overdue counts."""
        people = list(self.db.scalars(select(User).where(User.role == UserRole.EMPLOYEE, User.is_active.is_(True))))
        if not people:
            return []
        counts = {p.id: 0 for p in people}
        late = {p.id: 0 for p in people}
        for task in open_tasks:
            if task.assignee_id in counts:
                counts[task.assignee_id] += 1
                if task.due_date and task.due_date < today:
                    late[task.assignee_id] += 1
        heavy = [p for p in people if counts[p.id] >= OVERLOADED_OPEN or late[p.id] >= 2]
        light = [p for p in people if counts[p.id] <= HAS_ROOM_OPEN]
        lines = []
        if heavy:
            names = ", ".join(f"{p.full_name} ({counts[p.id]} open, {late[p.id]} late)" for p in heavy)
            lines.append(f"Overloaded: {names}.")
        if light:
            lines.append(f"Has room: {', '.join(f'{p.full_name} ({counts[p.id]} open)' for p in light)}.")
        if not lines:
            lines.append("Work is spread evenly across the team.")
        return lines

    def _projects_at_risk(self, today: date) -> list[tuple[str, int]]:
        """Active projects due within 7 days (or already past) and under 70% done."""
        projects = list(
            self.db.scalars(
                select(Project)
                .options(selectinload(Project.tasks))
                .where(Project.status == ProjectStatus.ACTIVE, Project.deadline.is_not(None))
            )
        )
        risky = []
        for project in projects:
            days_left = (project.deadline - today).days
            if days_left > 7 or not project.tasks:
                continue
            done = sum(1 for t in project.tasks if t.status == TaskStatus.COMPLETED)
            percent = round(done * 100 / len(project.tasks))
            if percent < 70:
                when = f"due in {days_left} {_plural(days_left, 'day')}" if days_left >= 0 else "past its deadline"
                risky.append((f"{project.name}: {percent}% done, {when}.", project.id))
        return risky


# --------------------------------- helpers ----------------------------------
def _owner(task: Task) -> str:
    """The assignee's name, or 'unassigned'."""
    return task.assignee.full_name if task.assignee else "unassigned"


def _plural(count: int, word: str) -> str:
    """'task' or 'tasks'."""
    return word if count == 1 else f"{word}s"


def _as_text(greeting: str, intro: str, sections: list[BriefSection], today: date) -> str:
    """The brief as plain text, ready to paste into Teams, Slack or an email."""
    lines = [f"Kairo morning brief · {today.strftime('%a %d %b %Y')}", "", greeting, intro]
    for section in sections:
        lines += ["", f"{section.icon} {section.title}"]
        lines += [f"• {item.text}" for item in section.items]
    return "\n".join(lines)


def _friendly_intro(greeting: str, headline: str, sections: list[_Section]) -> str | None:
    """Ask Ollama for two friendly opening sentences from the same facts. None = keep the rules' line."""
    facts = [headline] + [f"{s.title}: {item.text}" for s in sections for item in s.items[:3]]
    prompt = (
        "You write the opening of a team's morning standup brief. Using ONLY these facts, write at most "
        "two short, friendly sentences that say what matters most today. No greeting, no lists, "
        "no new facts or numbers.\n\nFacts:\n- " + "\n- ".join(facts)
    )
    answer = (_ask_ollama(prompt, as_json=False) or "").strip().strip('"')
    if not answer or len(answer) > 400:
        return None
    return answer
