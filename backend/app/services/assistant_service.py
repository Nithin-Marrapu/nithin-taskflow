"""
Kairo Assistant: a chat that knows your tasks and helps you get them done.

How it works
------------
The assistant has a small set of TOOLS (functions below in `AssistantTools`):
find tasks, suggest what to do next, summarise a project, show team workload,
propose a new task, propose a status change.

Two engines decide which tool to use:
  1. Ollama (when OLLAMA_URL is set): the LLM gets the question and the tool
     descriptions, asks for tools by name ("tool calling"), we run them with the
     user's own permissions and send back the results, and it writes the answer.
  2. Rules (always available): regular expressions spot common questions
     ("overdue", "due this week", "summarize X", "mark X done") and call the
     same tools. Used when Ollama isn't configured or doesn't answer.

Safety
------
- Tools only ever see what the user may see (they go through TaskService,
  which hides other people's tasks from employees).
- The assistant never changes anything itself. Creating or updating a task is
  returned as an ACTION; the person clicks Confirm and the browser calls the
  normal API, with all its normal checks.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.core.config import get_settings
from app.models import Project, Task, TaskStatus, User
from app.schemas.ai import AiSource
from app.schemas.assistant import AssistantAction, AssistantReply, ChatMessage
from app.schemas.task import SortOrder, TaskFilters, TaskOut, TaskSortField
from app.services.ai_service import AiService
from app.services.base import BaseService
from app.services.dashboard_service import DashboardService
from app.services.project_service import member_project_ids
from app.services.task_service import STATUS_LABELS, TaskService

logger = logging.getLogger("taskflow.assistant")

MAX_TOOL_ROUNDS = 4  # how many times the LLM may ask for tools before answering
MAX_TASKS_SHOWN = 8  # task cards under one answer
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

HELP_TEXT = (
    "I can help you with your tasks. Try:\n"
    "• What's due this week? / Show overdue tasks\n"
    "• What should I work on next?\n"
    "• Summarize <project name>\n"
    "• Mark <task name> as done / Start <task name>\n"
    "• Who has the least work? (admins)\n"
    "• Any cluster issues today? (Nutanix alerts)\n"
    "• Create a task: Fix login bug, high, Ravi, Friday (admins)"
)


# ---------------------------------------------------------------------------
# What one tool call produced
# ---------------------------------------------------------------------------
@dataclass
class ToolResult:
    """The text answer (for people and for the LLM), plus tasks to show and actions to offer."""

    text: str
    tasks: list[Task] = field(default_factory=list)
    actions: list[AssistantAction] = field(default_factory=list)


# ---------------------------------------------------------------------------
# The tools (shared by both engines)
# ---------------------------------------------------------------------------
class AssistantTools:
    """Every tool runs as `viewer`, so it can only see and propose what they're allowed to."""

    def __init__(self, db, viewer: User, today: date) -> None:
        """Keep the session, the person asking, and 'today' (fixed in tests)."""
        self.db, self.viewer, self.today = db, viewer, today
        self.tasks = TaskService(db)

    # ----------------------------- read tools ------------------------------
    def find_tasks(
        self,
        overdue: bool = False,
        due_within_days: int | None = None,
        status: str | None = None,
        search: str | None = None,
        person: str | None = None,
        include_completed: bool = False,
    ) -> ToolResult:
        """Tasks matching the conditions, soonest due first (open tasks only unless asked)."""
        filters = TaskFilters(
            overdue_only=overdue,
            status=_status_or_none(status),
            search=search or None,
            due_from=self.today if due_within_days is not None else None,
            due_to=self.today + timedelta(days=due_within_days) if due_within_days is not None else None,
            sort_by=TaskSortField.DUE_DATE,
            order=SortOrder.ASC,
            limit=100,
        )
        if person:
            match = self._person_named(person)
            if match is None:
                return ToolResult(f'I couldn\'t find anyone called "{person}".')
            filters.assignee_id = match.id

        found, _total = self.tasks.list_tasks(filters, viewer=self.viewer)
        if not include_completed and filters.status is None:
            found = [t for t in found if t.status != TaskStatus.COMPLETED]
        return ToolResult(_describe_tasks(found, self._what(overdue, due_within_days, person)), found)

    def next_tasks(self) -> ToolResult:
        """
        Open tasks in the order to tackle them: overdue first, then priority, then due date.
        Employees get their own tasks; admins get the most urgent work across the team.
        """
        filters = TaskFilters(limit=200, sort_by=TaskSortField.DUE_DATE, order=SortOrder.ASC)
        found, _ = self.tasks.list_tasks(filters, viewer=self.viewer)
        open_tasks = sorted(
            (t for t in found if t.status != TaskStatus.COMPLETED),
            key=lambda t: (not t.is_overdue, PRIORITY_ORDER[t.priority.value], t.due_date or date.max),
        )
        if not open_tasks:
            return ToolResult("There are no open tasks. Nice work! 🎉")
        first = open_tasks[0]
        if self.viewer.is_admin:
            owner = first.assignee.full_name if first.assignee else "nobody yet"
            return ToolResult(
                f'Most urgent across the team: "{first.title}" ({owner}). {len(open_tasks)} open tasks in total.',
                open_tasks,
            )
        reason = (
            "it's overdue"
            if first.is_overdue
            else f"it's {first.priority.value} priority"
            + (f" and due {_when(first.due_date, self.today)}" if first.due_date else "")
        )
        text = f'Start with "{first.title}" ({reason}). You have {len(open_tasks)} open {_plural(len(open_tasks))}.'
        actions = []
        if first.status == TaskStatus.TODO:
            actions.append(_status_action(first, TaskStatus.IN_PROGRESS))
        return ToolResult(text, open_tasks, actions)

    def project_summary(self, project: str) -> ToolResult:
        """How a project is doing, in a few sentences."""
        match = self._project_named(project)
        if match is None:
            names = ", ".join(p.name for p in self._visible_projects()) or "none yet"
            return ToolResult(f'I couldn\'t find a project called "{project}". Projects you can see: {names}.')
        summary = AiService(self.db).summarize_project(match.id, viewer=self.viewer, today=self.today)
        return ToolResult(" ".join(summary.highlights))

    def team_workload(self) -> ToolResult:
        """Open tasks per person, least busy first (admins only)."""
        if not self.viewer.is_admin:
            return ToolResult("Team workload is only available to admins.")
        rows = [r for r in DashboardService(self.db).summary(self.viewer).tasks_by_employee if r.user_id]
        if not rows:
            return ToolResult("There are no employees yet.")
        rows.sort(key=lambda r: (r.todo + r.in_progress + r.review, r.full_name))
        lines = [
            f"• {r.full_name}: {r.todo + r.in_progress + r.review} open ({r.in_progress} in progress)" for r in rows
        ]
        least = rows[0]
        return ToolResult(f"{least.full_name} has the least open work right now.\n" + "\n".join(lines))

    def infra_alerts(self) -> ToolResult:
        """Open Nutanix Prism Central alerts and their tasks (admins see all; employees see theirs)."""
        from app.models import AlertState, InfraAlert  # local import: only needed for this tool

        alerts = list(
            self.db.scalars(
                select(InfraAlert).where(InfraAlert.state == AlertState.OPEN).order_by(InfraAlert.first_seen.desc())
            )
        )
        visible = [a for a in alerts if a.task and (self.viewer.is_admin or a.task.assignee_id == self.viewer.id)]
        if not visible:
            return ToolResult("No open Nutanix alerts right now. The clusters look healthy. ✅")
        critical = sum(1 for a in visible if a.severity.value == "critical")
        worst = next((a for a in visible if a.severity.value == "critical"), visible[0])
        text = (
            f"{len(visible)} open Nutanix {('alert' if len(visible) == 1 else 'alerts')}"
            f" ({critical} critical). Most urgent: {worst.title}"
            + (f" on {worst.entity}" if worst.entity else "")
            + "."
        )
        return ToolResult(text, [a.task for a in visible])

    # --------------------------- proposing tools ---------------------------
    def propose_task(self, description: str) -> ToolResult:
        """Turn a description into a task draft for the admin to confirm (nothing is saved)."""
        if not self.viewer.is_admin:
            return ToolResult("Only admins can create tasks. Ask your admin, or comment on an existing task.")
        draft = AiService(self.db).draft_task(description, today=self.today)
        who = f" for {draft.assignee_name}" if draft.assignee_name else ""
        when = f", due {_when(draft.due_date, self.today)}" if draft.due_date else ""
        text = f'Here\'s a draft: "{draft.title}"{who}, {draft.priority.value} priority{when}. Review it and create it.'
        return ToolResult(
            text, actions=[AssistantAction(kind="create_task", label="Review & create task", draft=draft)]
        )

    def propose_status(self, task_title: str, status: str) -> ToolResult:
        """Find one of the viewer's tasks by name and offer to move it to `status`."""
        new_status = _status_or_none(status)
        if new_status is None:
            return ToolResult(f'"{status}" isn\'t a status. Use To Do, In Progress or Completed.')
        task, candidates = self._pick_task(task_title)
        if task is None and not candidates:
            return ToolResult(f'I couldn\'t find a task called "{task_title}" that you can change.')
        if task is None:
            return ToolResult("Which one do you mean?", candidates[:MAX_TASKS_SHOWN])
        if task.status == new_status:
            return ToolResult(f'"{task.title}" is already {STATUS_LABELS[new_status]}.', [task])
        return ToolResult(
            f'Ready to move "{task.title}" from {STATUS_LABELS[task.status]} to {STATUS_LABELS[new_status]}.',
            [task],
            [_status_action(task, new_status)],
        )

    # ------------------------------- helpers -------------------------------
    def _visible_projects(self) -> list[Project]:
        """Projects the viewer can see (employees: only ones with their tasks)."""
        projects = list(self.db.scalars(select(Project).order_by(Project.name)))
        if self.viewer.is_admin:
            return projects
        mine = set(self.db.scalars(member_project_ids(self.viewer.id)))
        return [p for p in projects if p.id in mine]

    def _project_named(self, name: str) -> Project | None:
        """Best match for a project name: exact, then contains, then shares a word."""
        return _best_match(name, self._visible_projects(), lambda p: p.name)

    def _person_named(self, name: str) -> User | None:
        """An active user whose full or first name matches."""
        people = list(self.db.scalars(select(User).where(User.is_active.is_(True))))
        return _best_match(name, people, lambda u: u.full_name)

    def _pick_task(self, title: str) -> tuple[Task | None, list[Task]]:
        """
        Find the one task the user means, among tasks they can see.

        Returns (task, []) when it's clear, or (None, candidates) to ask "which one?".
        Clear means: an exact title, or exactly one title containing the words,
        or one title sharing more words than any other.
        """
        found, _ = self.tasks.list_tasks(TaskFilters(limit=200), viewer=self.viewer)
        wanted = title.lower().strip(" \"'")
        exact = [t for t in found if t.title.lower() == wanted]
        if exact:
            return exact[0], []
        contains = [t for t in found if wanted in t.title.lower()]
        if len(contains) == 1:
            return contains[0], []
        if contains:
            return None, contains

        # No title contains the phrase: rank by shared words.
        words = set(re.findall(r"\w+", wanted)) - {"the", "a", "task", "my"}
        scored = sorted(
            ((len(words & set(re.findall(r"\w+", t.title.lower()))), t) for t in found),
            key=lambda pair: -pair[0],
        )
        scored = [(score, t) for score, t in scored if score > 0]
        if not scored:
            return None, []
        if len(scored) == 1 or scored[0][0] > scored[1][0]:
            return scored[0][1], []
        return None, [t for score, t in scored if score == scored[0][0]]

    def _what(self, overdue: bool, due_within_days: int | None, person: str | None) -> str:
        """Words describing a search, e.g. 'overdue tasks for Ravi'."""
        what = "overdue tasks" if overdue else "open tasks"
        if due_within_days == 0:
            what += " due today"
        elif due_within_days is not None:
            what += f" due in the next {due_within_days} days"
        return what + (f" for {person}" if person else "")


# ---------------------------------------------------------------------------
# The service: picks an engine and builds the reply
# ---------------------------------------------------------------------------
class AssistantService(BaseService):
    """Answer one chat turn."""

    def chat(self, messages: list[ChatMessage], viewer: User, today: date | None = None) -> AssistantReply:
        """Use Ollama when configured (falling back to rules on any problem), else rules."""
        tools = AssistantTools(self.db, viewer, today or date.today())
        if get_settings().ollama_url:
            reply = _chat_with_llm(messages, tools)
            if reply is not None:
                return reply
        return _answer_with_rules(messages[-1].content, tools)


# ---------------------------------------------------------------------------
# Engine 1: rules
# ---------------------------------------------------------------------------
def _answer_with_rules(question: str, tools: AssistantTools) -> AssistantReply:
    """Spot what the question is about and call the matching tool."""
    text = question.strip()
    lower = text.lower()
    result = _route(text, lower, tools)
    return _reply(result, source="rules")


def _route(text: str, lower: str, tools: AssistantTools) -> ToolResult:
    """The rules, checked in order. The first one that fits wins."""
    if re.fullmatch(r"(hi|hello|hey|help|what can you do\??|menu)[!. ]*", lower):
        return ToolResult(f"Hi {tools.viewer.full_name.split()[0]}! " + HELP_TEXT)

    create = re.match(
        r"^(?:please\s+)?(?:create|add|new|make)\s+(?:a\s+)?(?:new\s+)?task\s*(?:to|:|-|for)?\s*(.+)", text, re.I
    )
    if create:
        return tools.propose_task(create.group(1))

    status_change = _status_request(text)
    if status_change:
        return tools.propose_status(*status_change)

    summary = re.search(
        r"(?:summar\w*|status of|how is|how's|progress (?:of|on))\s+(?:the\s+)?(.+?)(?:\s+project)?\s*\??$", lower
    )
    if summary:
        return tools.project_summary(summary.group(1))

    if re.search(r"cluster|nutanix|prism|infra|alert|incident|outage", lower):
        return tools.infra_alerts()

    if re.search(r"workload|least (?:work|busy)|who(?:'s| is) (?:free|available)|busiest", lower):
        return tools.team_workload()

    if re.search(r"(?:what|which).*(?:next|first|start)|priorit|focus|what should i", lower):
        return tools.next_tasks()

    person = _person_in(lower)
    if "overdue" in lower or "late" in lower:
        return tools.find_tasks(overdue=True, person=person)
    days = _days_asked(lower)
    if days is not None:
        return tools.find_tasks(due_within_days=days, person=person)
    if person or re.search(r"\bmy tasks\b|\bmy work\b|\ball tasks\b|\bopen tasks\b", lower):
        return tools.find_tasks(person=person)

    keywords = " ".join(w for w in re.findall(r"[a-z0-9]+", lower) if w not in _STOP_WORDS)
    if keywords:
        found = tools.find_tasks(search=keywords, include_completed=True)
        if found.tasks:
            return found
    return ToolResult("I'm not sure what you mean. " + HELP_TEXT)


_STOP_WORDS = {
    "show",
    "me",
    "find",
    "the",
    "a",
    "an",
    "task",
    "tasks",
    "about",
    "for",
    "is",
    "are",
    "what",
    "where",
    "please",
    "can",
    "you",
    "of",
    "to",
    "on",
    "in",
    "with",
    "list",
    "any",
    "i",
    "do",
    "have",
}


def _status_request(text: str) -> tuple[str, str] | None:
    """'Mark X as done' / 'complete X' / 'start X' / 'reopen X' → (task title, status)."""
    patterns = [
        (r"^(?:mark|set|move)\s+(.+?)\s+(?:as\s+|to\s+)?(done|complete|completed|finished)\.?$", "completed"),
        (r"^(?:mark|set|move)\s+(.+?)\s+(?:as\s+|to\s+)?(in progress|started)\.?$", "in_progress"),
        (r"^(?:mark|set|move)\s+(.+?)\s+(?:as\s+|to\s+|back to\s+)?(to ?do)\.?$", "todo"),
        (r"^(?:mark|set|move|send)\s+(.+?)\s+(?:as\s+|to\s+|for\s+)?(review|ready for review)\.?$", "review"),
        (r"^(?:complete|finish|close)\s+(.+?)\.?$", "completed"),
        (r"^(?:i(?:'ve| have)?\s+)?(?:finished|completed|done with)\s+(.+?)\.?$", "completed"),
        (r"^(?:start|begin)\s+(?:working on\s+)?(.+?)\.?$", "in_progress"),
        (r"^reopen\s+(.+?)\.?$", "todo"),
    ]
    for pattern, status in patterns:
        match = re.match(pattern, text.strip(), re.I)
        if match:
            return match.group(1).strip(" \"'"), status
    return None


def _days_asked(lower: str) -> int | None:
    """How many days ahead the question means: today 0, tomorrow 1, this week 7, 'next N days' N."""
    if "today" in lower:
        return 0
    if "tomorrow" in lower:
        return 1
    days = re.search(r"next (\d{1,2}) days", lower)
    if days:
        return int(days.group(1))
    if re.search(r"this week|next week|due soon|coming up|upcoming|\bdue\b", lower):
        return 7
    return None


def _person_in(lower: str) -> str | None:
    """'Ravi's tasks' / 'tasks for Ravi' / 'assigned to Ravi Kumar' → 'ravi' (or None)."""
    match = re.search(r"(?:for|assigned to|of)\s+([a-z]+(?:\s[a-z]+)?)(?:'s)?\b", lower) or re.search(
        r"\b([a-z]+)'s\s+(?:tasks|work)", lower
    )
    if not match:
        return None
    name = match.group(1).strip()
    return None if name in {"me", "my", "this", "next", "today", "tomorrow", "the", "all"} else name


# ---------------------------------------------------------------------------
# Engine 2: Ollama with tool calling
# ---------------------------------------------------------------------------
TOOL_SPECS = [
    {
        "name": "infra_alerts",
        "description": "Open Nutanix Prism Central alerts (cluster, host, VM, storage problems) and their tasks.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "find_tasks",
        "description": (
            "Search tasks the user can see. "
            "Use for questions about due dates, overdue work, a person's tasks or a keyword."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "overdue": {"type": "boolean", "description": "Only overdue tasks"},
                "due_within_days": {
                    "type": "integer",
                    "description": "Due between today and this many days ahead (0 = today)",
                },
                "status": {"type": "string", "enum": ["todo", "in_progress", "review", "completed"]},
                "search": {"type": "string", "description": "Words in the title or description"},
                "person": {"type": "string", "description": "Name of the person the tasks are assigned to"},
            },
        },
    },
    {
        "name": "next_tasks",
        "description": "The user's own open tasks in the order to do them.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "project_summary",
        "description": "Progress, overdue and upcoming work for one project.",
        "parameters": {"type": "object", "properties": {"project": {"type": "string"}}, "required": ["project"]},
    },
    {
        "name": "team_workload",
        "description": "Open tasks per person (admins only).",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "propose_task",
        "description": (
            "Prepare a NEW task for the admin to confirm. Pass the whole request: title, person, priority, due date."
        ),
        "parameters": {
            "type": "object",
            "properties": {"description": {"type": "string"}},
            "required": ["description"],
        },
    },
    {
        "name": "propose_status",
        "description": "Prepare a status change of an existing task for the user to confirm.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_title": {"type": "string"},
                "status": {"type": "string", "enum": ["todo", "in_progress", "review", "completed"]},
            },
            "required": ["task_title", "status"],
        },
    },
]


def _chat_with_llm(messages: list[ChatMessage], tools: AssistantTools) -> AssistantReply | None:
    """Let the LLM call tools, then write the answer. Returns None if Ollama fails (rules take over)."""
    viewer = tools.viewer
    system = (
        f"You are Kairo Assistant inside a task manager. Today is {tools.today.isoformat()} "
        f"({tools.today.strftime('%A')}). You are helping {viewer.full_name}, who is an {viewer.role.value}. "
        "Use the tools to look up real data; never invent tasks, people or dates. "
        "To create or change a task, use the propose_ tools: the user confirms with a button. "
        "Answer in 1-3 short sentences. Don't list every task: they are shown as cards under your answer."
    )
    chat = [{"role": "system", "content": system}] + [m.model_dump() for m in messages[-10:]]
    gathered = ToolResult(text="")

    for _round in range(MAX_TOOL_ROUNDS):
        message = _ollama_chat(chat)
        if message is None:
            return None
        calls = message.get("tool_calls") or []
        if not calls:
            answer = (message.get("content") or "").strip() or gathered.text or "Done."
            return _reply(ToolResult(answer, gathered.tasks, gathered.actions), source="ollama")
        chat.append(message)
        for call in calls:
            result = _run_tool(tools, call.get("function", {}))
            gathered.tasks += [t for t in result.tasks if t not in gathered.tasks]
            gathered.actions += result.actions
            gathered.text = result.text
            chat.append({"role": "tool", "content": json.dumps(_tool_payload(result))})

    # The model kept calling tools: answer with what the last tool said.
    return _reply(gathered, source="ollama")


def _run_tool(tools: AssistantTools, function: dict) -> ToolResult:
    """Run one tool the LLM asked for, with only the arguments that tool accepts."""
    name = function.get("name", "")
    arguments = function.get("arguments") or {}
    if isinstance(arguments, str):  # some models send arguments as a JSON string
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = {}
    handlers = {
        "find_tasks": tools.find_tasks,
        "next_tasks": tools.next_tasks,
        "project_summary": tools.project_summary,
        "team_workload": tools.team_workload,
        "infra_alerts": tools.infra_alerts,
        "propose_task": tools.propose_task,
        "propose_status": tools.propose_status,
    }
    handler = handlers.get(name)
    if handler is None:
        return ToolResult(f"Unknown tool {name}.")
    allowed = _parameter_names(name)
    try:
        return handler(**{k: v for k, v in arguments.items() if k in allowed})
    except TypeError:  # missing a required argument
        return ToolResult(f"The {name} tool needs more information.")


def _parameter_names(tool_name: str) -> set[str]:
    """The argument names a tool accepts, from TOOL_SPECS."""
    spec = next(s for s in TOOL_SPECS if s["name"] == tool_name)
    return set(spec["parameters"].get("properties", {}))


def _tool_payload(result: ToolResult) -> dict:
    """What the LLM sees from a tool: the text and a short list of tasks (never more than it needs)."""
    return {
        "result": result.text,
        "tasks": [
            {
                "title": t.title,
                "project": t.project_name,
                "status": t.status.value,
                "priority": t.priority.value,
                "assignee": t.assignee.full_name if t.assignee else None,
                "due": t.due_date.isoformat() if t.due_date else None,
                "overdue": t.is_overdue,
            }
            for t in result.tasks[:MAX_TASKS_SHOWN]
        ],
        "suggested_actions": [a.label for a in result.actions],
    }


def _ollama_chat(chat: list[dict]) -> dict | None:
    """One call to Ollama's /api/chat with the tools. Returns the assistant message, or None on any problem."""
    settings = get_settings()
    payload = {
        "model": settings.ollama_model,
        "messages": chat,
        "tools": [{"type": "function", "function": spec} for spec in TOOL_SPECS],
        "stream": False,
    }
    request = Request(
        f"{settings.ollama_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=settings.ollama_timeout_seconds) as response:  # noqa: S310 (our own config)
            return json.loads(response.read()).get("message")
    except Exception as error:  # down, slow, model missing, no tool support... use the rules instead
        logger.warning("Ollama chat unavailable (%s), using rules instead", error)
        return None


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _reply(result: ToolResult, source: AiSource) -> AssistantReply:
    """Turn a tool result into the API answer (task cards limited to a few)."""
    return AssistantReply(
        reply=result.text,
        tasks=[TaskOut.model_validate(t) for t in result.tasks[:MAX_TASKS_SHOWN]],
        actions=result.actions,
        source=source,
    )


def _describe_tasks(tasks: list[Task], what: str) -> str:
    """'You have 3 overdue tasks. The most urgent is "X" (due yesterday).'"""
    if not tasks:
        return f"No {what}. 🎉"
    first = tasks[0]
    due = f" (due {first.due_date.strftime('%d %b')})" if first.due_date else ""
    more = f" Showing the first {MAX_TASKS_SHOWN}." if len(tasks) > MAX_TASKS_SHOWN else ""
    return f'{len(tasks)} {what.replace("tasks", _plural(len(tasks)), 1)}. First up: "{first.title}"{due}.{more}'


def _status_action(task: Task, status: TaskStatus) -> AssistantAction:
    """A Confirm button that moves a task to `status`."""
    return AssistantAction(
        kind="update_status", label=f'Mark "{task.title}" as {STATUS_LABELS[status]}', task_id=task.id, status=status
    )


def _status_or_none(value: str | None) -> TaskStatus | None:
    """'done' / 'completed' / 'in progress' / 'to do' → TaskStatus, anything else → None."""
    if not value:
        return None
    key = value.lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "done": "completed",
        "complete": "completed",
        "finished": "completed",
        "started": "in_progress",
        "in_review": "review",
        "ready_for_review": "review",
        "to_do": "todo",
    }
    try:
        return TaskStatus(aliases.get(key, key))
    except ValueError:
        return None


def _best_match(wanted: str, items: list, name_of) -> object | None:
    """Exact name, then 'contains', then the most shared words (case-insensitive)."""
    wanted = wanted.lower().strip(" ?.!\"'")
    if not wanted:
        return None
    for item in items:
        if name_of(item).lower() == wanted:
            return item
    for item in items:
        name = name_of(item).lower()
        if wanted in name or name.split()[0] == wanted:
            return item
    wanted_words = set(re.findall(r"\w+", wanted)) - {"the", "project", "app"}
    scored = [(len(wanted_words & set(re.findall(r"\w+", name_of(i).lower()))), i) for i in items]
    best = max(scored, key=lambda pair: pair[0], default=(0, None))
    return best[1] if best[0] > 0 else None


def _when(day: date | None, today: date) -> str:
    """'today', 'tomorrow', 'yesterday', or '05 Jan'."""
    if day is None:
        return "with no due date"
    offset = (day - today).days
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(offset, day.strftime("%d %b"))


def _plural(count: int) -> str:
    """task / tasks"""
    return "task" if count == 1 else "tasks"
