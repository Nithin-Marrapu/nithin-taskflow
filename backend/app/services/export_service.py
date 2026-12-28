"""
CSV exports: download tasks or the leaderboard as a spreadsheet file.

CSV opens directly in Excel and Google Sheets. Cells that start with = + - or @
are prefixed with an apostrophe, so a task titled "=HYPERLINK(...)" can't run
as a formula when someone opens the file ("CSV injection").
"""

import csv
import io
from collections.abc import Iterable

from app.models import Task
from app.schemas.leaderboard import LeaderboardOut

# Characters that make Excel treat a cell as a formula.
FORMULA_START = ("=", "+", "-", "@")

TASK_COLUMNS = ["ID", "Title", "Project", "Status", "Priority", "Assignee", "Due date", "Overdue", "Completed at"]
LEADERBOARD_COLUMNS = ["Rank", "Name", "Job title", "Points", "Completed", "On time %", "High priority", "Badges"]


def tasks_to_csv(tasks: Iterable[Task]) -> str:
    """One row per task, with readable values (names instead of ids)."""
    rows = (
        [
            task.id,
            task.title,
            task.project_name,
            task.status.value,
            task.priority.value,
            task.assignee.full_name if task.assignee else "Unassigned",
            task.due_date.isoformat() if task.due_date else "",
            "yes" if task.is_overdue else "no",
            task.completed_at.strftime("%Y-%m-%d %H:%M") if task.completed_at else "",
        ]
        for task in tasks
    )
    return _write_csv(TASK_COLUMNS, rows)


def leaderboard_to_csv(board: LeaderboardOut) -> str:
    """One row per ranked employee."""
    rows = (
        [
            entry.rank,
            entry.full_name,
            entry.job_title or "",
            entry.points,
            entry.completed,
            entry.on_time_rate,
            entry.high_priority_completed,
            " ".join(entry.badges),
        ]
        for entry in board.entries
    )
    return _write_csv(LEADERBOARD_COLUMNS, rows)


def _write_csv(header: list[str], rows: Iterable[list]) -> str:
    """Turn a header and rows into CSV text, neutralising formula-like cells."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe_cell(value) for value in row])
    return buffer.getvalue()


def _safe_cell(value) -> str:
    """Make a value safe to open in a spreadsheet."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA_START) else text
