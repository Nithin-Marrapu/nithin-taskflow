/**
 * Calendar: every task placed on its due date, one month at a time.
 *
 * Admins see all tasks, employees see their own (the API decides).
 * Colours: priority on the left edge, red = overdue, faded and struck through = completed.
 * Click a task to open it. Reloads live when tasks change.
 */
import { useCallback, useEffect, useMemo, useState } from "react";

import { tasksApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import { ErrorBox } from "../components/ui.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";

const WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** A Date as "yyyy-mm-dd" in local time (toISOString would shift it to UTC). */
function toKey(date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

/** The 6 weeks × 7 days shown for a month, starting on the Monday on/before the 1st. */
function monthGrid(firstOfMonth) {
  const start = new Date(firstOfMonth);
  start.setDate(1 - ((firstOfMonth.getDay() + 6) % 7)); // getDay(): Sunday = 0, so shift to Monday = 0
  return Array.from({ length: 42 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
}

export default function CalendarPage() {
  const today = new Date();
  const [month, setMonth] = useState(new Date(today.getFullYear(), today.getMonth(), 1));
  const [tasks, setTasks] = useState([]);
  const [error, setError] = useState("");
  const [viewing, setViewing] = useState(null);

  const days = useMemo(() => monthGrid(month), [month]);
  const firstKey = toKey(days[0]);
  const lastKey = toKey(days[days.length - 1]);

  // Load every task due between the first and last day shown.
  const load = useCallback(() => {
    tasksApi
      .list({ due_from: firstKey, due_to: lastKey, limit: 200, sort_by: "priority", order: "desc" })
      .then((page) => {
        setTasks(page.items);
        setError("");
      })
      .catch((err) => setError(err.message));
  }, [firstKey, lastKey]);

  useEffect(load, [load]);
  useLiveEvent(["task_changed"], load);

  // Group tasks by due date: { "2026-12-31": [task, task], ... }
  const tasksByDay = useMemo(() => {
    const groups = {};
    tasks.forEach((task) => (groups[task.due_date] ??= []).push(task));
    return groups;
  }, [tasks]);

  const moveMonth = (delta) => setMonth(new Date(month.getFullYear(), month.getMonth() + delta, 1));
  const todayKey = toKey(today);
  const title = month.toLocaleDateString("en-GB", { month: "long", year: "numeric" });

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Calendar</h1>
          <p className="muted">Tasks on their due dates. Click one to open it.</p>
        </div>
        <div className="calendar-nav">
          <button className="btn btn-small" onClick={() => moveMonth(-1)} aria-label="Previous month">←</button>
          <strong className="calendar-title">{title}</strong>
          <button className="btn btn-small" onClick={() => moveMonth(1)} aria-label="Next month">→</button>
          <button className="btn btn-small" onClick={() => setMonth(new Date(today.getFullYear(), today.getMonth(), 1))}>
            Today
          </button>
        </div>
      </div>

      <ErrorBox message={error} />

      <div className="calendar card">
        {WEEKDAY_NAMES.map((name) => <div key={name} className="calendar-weekday">{name}</div>)}
        {days.map((day) => {
          const key = toKey(day);
          const inMonth = day.getMonth() === month.getMonth();
          const dayTasks = tasksByDay[key] ?? [];
          return (
            <div key={key} className={`calendar-day ${inMonth ? "" : "other-month"} ${key === todayKey ? "today" : ""}`}>
              <div className="calendar-date">{day.getDate()}</div>
              {dayTasks.map((task) => (
                <button
                  key={task.id}
                  className={`calendar-task priority-${task.priority} ${task.is_overdue ? "overdue" : ""} ${task.status === "completed" ? "done" : ""}`}
                  onClick={() => setViewing(task)}
                  title={`${task.title} · ${task.project_name}${task.assignee ? ` · ${task.assignee.full_name}` : ""}`}
                >
                  {task.title}
                </button>
              ))}
            </div>
          );
        })}
      </div>

      <div className="chart-legend">
        <span><i className="legend-swatch priority-high" />High</span>
        <span><i className="legend-swatch priority-medium" />Medium</span>
        <span><i className="legend-swatch priority-low" />Low</span>
        <span><i className="legend-swatch overdue" />Overdue</span>
      </div>

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
