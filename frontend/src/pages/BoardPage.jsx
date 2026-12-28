/**
 * "My Board": a Kanban board for employees (like Trello).
 *
 * Three columns: To Do, In Progress, Completed. Drag a card to another
 * column to change the task's status. The card moves straight away
 * ("optimistic update"); if the server refuses, it jumps back and an
 * error is shown.
 *
 * Uses the browser's built-in drag-and-drop, so no extra library is needed.
 *
 * Filters (search, project, priority) work in the browser on the tasks
 * already loaded, so they are instant and dragging keeps working.
 *
 * Live: when an admin assigns or edits a task, the board reloads by itself,
 * and cards that just arrived slide in with a glow.
 * Effects: the card tilts while dragged, the column pulses on drop, and
 * dropping into Completed fires confetti 🎉.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { tasksApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { confetti } from "../utils/effects.js";
import { EmptyState, ErrorBox, PriorityBadge } from "../components/ui.jsx";
import { PRIORITY_OPTIONS, STATUS_OPTIONS, formatDate } from "../utils/format.js";

const EMPTY_FILTERS = { search: "", project: "", priority: "" };

// True if a task matches every filter that is set (empty filters match everything).
function matchesFilters(task, filters) {
  const text = filters.search.trim().toLowerCase();
  const inText = !text || `${task.title} ${task.description || ""}`.toLowerCase().includes(text);
  const inProject = !filters.project || task.project_name === filters.project;
  const inPriority = !filters.priority || task.priority === filters.priority;
  return inText && inProject && inPriority;
}

// One draggable card.
function TaskCard({ task, onOpen, isNew }) {
  const [dragging, setDragging] = useState(false); // tilts the card while it's being dragged

  // Remember which task is being dragged, so the column knows what was dropped.
  const handleDragStart = (event) => {
    event.dataTransfer.setData("text/plain", String(task.id));
    event.dataTransfer.effectAllowed = "move";
    setDragging(true);
  };

  return (
    <div
      className={`board-card ${task.is_overdue ? "board-card-overdue" : ""} ${dragging ? "is-dragging" : ""} ${isNew ? "card-new" : ""}`}
      draggable
      onDragStart={handleDragStart}
      onDragEnd={() => setDragging(false)}
      onClick={() => onOpen(task)}
    >
      <div className="board-card-title">{task.title}</div>
      <div className="muted small">{task.project_name}</div>
      <div className="board-card-footer">
        <PriorityBadge priority={task.priority} />
        <span className={`small ${task.is_overdue ? "text-red" : "muted"}`}>
          {task.due_date ? `Due ${formatDate(task.due_date)}` : "No due date"}
        </span>
      </div>
    </div>
  );
}

// One column that cards can be dropped into.
function BoardColumn({ status, label, tasks, onDropTask, onOpen, newIds }) {
  const [isOver, setIsOver] = useState(false); // highlight while a card hovers over it
  const [pulse, setPulse] = useState(false); // short "thump" right after a drop

  // The browser only allows a drop if dragover calls preventDefault().
  const handleDragOver = (event) => {
    event.preventDefault();
    setIsOver(true);
  };

  // A card was dropped here: tell the page which task and which status.
  const handleDrop = (event) => {
    event.preventDefault();
    setIsOver(false);
    setPulse(true);
    setTimeout(() => setPulse(false), 450);
    onDropTask(Number(event.dataTransfer.getData("text/plain")), status, { x: event.clientX, y: event.clientY });
  };

  return (
    <section
      className={`board-column column-${status} ${isOver ? "board-column-over" : ""} ${pulse ? "drop-pulse" : ""}`}
      onDragOver={handleDragOver}
      onDragLeave={() => setIsOver(false)}
      onDrop={handleDrop}
    >
      <header className="board-column-header">
        <span>{label}</span>
        <span className="count">{tasks.length}</span>
      </header>
      <div className="board-column-body">
        {tasks.map((task) => <TaskCard key={task.id} task={task} onOpen={onOpen} isNew={newIds.has(task.id)} />)}
        {tasks.length === 0 && <div className="board-empty">Drop tasks here</div>}
      </div>
    </section>
  );
}

// The page: loads the employee's tasks and handles moving them.
export default function BoardPage() {
  const [tasks, setTasks] = useState(null);
  const [error, setError] = useState("");
  const [viewing, setViewing] = useState(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const knownIds = useRef(null); // task ids already on the board (null until the first load)
  const [newIds, setNewIds] = useState(new Set()); // tasks that just arrived live: they glow

  // The API only returns the logged-in employee's own tasks.
  const loadTasks = useCallback(() => {
    tasksApi
      .list({ limit: 200, sort_by: "priority", order: "desc" })
      .then((page) => {
        // Anything not seen before (after the first load) has just arrived live.
        if (knownIds.current) {
          const arrived = new Set(page.items.filter((t) => !knownIds.current.has(t.id)).map((t) => t.id));
          if (arrived.size) {
            setNewIds(arrived);
            setTimeout(() => setNewIds(new Set()), 2500);
          }
        }
        knownIds.current = new Set(page.items.map((t) => t.id));
        setTasks(page.items);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(loadTasks, [loadTasks]);
  useLiveEvent(["task_changed"], loadTasks); // a task was assigned, edited or moved somewhere else

  // Move a task to a new column: update the screen first, then save.
  const moveTask = async (taskId, newStatus, dropPoint) => {
    const task = tasks.find((t) => t.id === taskId);
    if (!task || task.status === newStatus) return;

    const previous = tasks;
    setTasks(tasks.map((t) => (t.id === taskId ? { ...t, status: newStatus } : t)));
    setError("");
    try {
      const saved = await tasksApi.update(taskId, { status: newStatus });
      setTasks((current) => current.map((t) => (t.id === taskId ? saved : t)));
      if (newStatus === "completed" && dropPoint) confetti(dropPoint.x, dropPoint.y); // 🎉
    } catch (err) {
      setTasks(previous); // undo the move if the server refused
      setError(`Could not move "${task.title}": ${err.message}`);
    }
  };

  if (tasks === null && !error) return <div className="page-loading">Loading your board…</div>;

  // Returns a change handler for one filter, e.g. setFilter("priority").
  const setFilter = (field) => (event) => setFilters({ ...filters, [field]: event.target.value });

  const allTasks = tasks || [];
  const projectNames = [...new Set(allTasks.map((t) => t.project_name))].sort(); // for the dropdown
  const visibleTasks = allTasks.filter((t) => matchesFilters(t, filters));
  const hasFilters = JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>My board</h1>
          <p className="muted">Drag a card to another column to update its status. Click a card for details.</p>
        </div>
      </div>

      {/* ---------------- Filters ---------------- */}
      {allTasks.length > 0 && (
        <div className="toolbar">
          <input className="search" placeholder="Search your tasks…" value={filters.search} onChange={setFilter("search")} />
          <select value={filters.project} onChange={setFilter("project")} aria-label="Filter by project">
            <option value="">All projects</option>
            {projectNames.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
          <select value={filters.priority} onChange={setFilter("priority")} aria-label="Filter by priority">
            <option value="">All priorities</option>
            {PRIORITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          {hasFilters && (
            <>
              <span className="muted small">Showing {visibleTasks.length} of {allTasks.length}</span>
              <button className="btn btn-ghost" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>
            </>
          )}
        </div>
      )}

      <ErrorBox message={error} />

      {tasks && tasks.length === 0 ? (
        <EmptyState title="No tasks assigned to you yet" hint="When an admin assigns you a task, it appears here." />
      ) : (
        <div className="board">
          {STATUS_OPTIONS.map((option) => (
            <BoardColumn
              key={option.value}
              status={option.value}
              label={option.label}
              tasks={visibleTasks.filter((t) => t.status === option.value)}
              onDropTask={moveTask}
              onOpen={setViewing}
              newIds={newIds}
            />
          ))}
        </div>
      )}

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
