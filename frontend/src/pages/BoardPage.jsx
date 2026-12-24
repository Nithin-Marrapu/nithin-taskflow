/**
 * "My Board": a Kanban board for employees (like Trello).
 *
 * Three columns: To Do, In Progress, Completed. Drag a card to another
 * column to change the task's status. The card moves straight away
 * ("optimistic update"); if the server refuses, it jumps back and an
 * error is shown.
 *
 * Uses the browser's built-in drag-and-drop, so no extra library is needed.
 */
import { useEffect, useState } from "react";

import { tasksApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import { EmptyState, ErrorBox, PriorityBadge } from "../components/ui.jsx";
import { STATUS_OPTIONS, formatDate } from "../utils/format.js";

// One draggable card.
function TaskCard({ task, onOpen }) {
  // Remember which task is being dragged, so the column knows what was dropped.
  const handleDragStart = (event) => {
    event.dataTransfer.setData("text/plain", String(task.id));
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <div
      className={`board-card ${task.is_overdue ? "board-card-overdue" : ""}`}
      draggable
      onDragStart={handleDragStart}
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
function BoardColumn({ status, label, tasks, onDropTask, onOpen }) {
  const [isOver, setIsOver] = useState(false); // highlight while a card hovers over it

  // The browser only allows a drop if dragover calls preventDefault().
  const handleDragOver = (event) => {
    event.preventDefault();
    setIsOver(true);
  };

  // A card was dropped here: tell the page which task and which status.
  const handleDrop = (event) => {
    event.preventDefault();
    setIsOver(false);
    onDropTask(Number(event.dataTransfer.getData("text/plain")), status);
  };

  return (
    <section
      className={`board-column column-${status} ${isOver ? "board-column-over" : ""}`}
      onDragOver={handleDragOver}
      onDragLeave={() => setIsOver(false)}
      onDrop={handleDrop}
    >
      <header className="board-column-header">
        <span>{label}</span>
        <span className="count">{tasks.length}</span>
      </header>
      <div className="board-column-body">
        {tasks.map((task) => <TaskCard key={task.id} task={task} onOpen={onOpen} />)}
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

  // The API only returns the logged-in employee's own tasks.
  useEffect(() => {
    tasksApi
      .list({ limit: 200, sort_by: "priority", order: "desc" })
      .then((page) => setTasks(page.items))
      .catch((err) => setError(err.message));
  }, []);

  // Move a task to a new column: update the screen first, then save.
  const moveTask = async (taskId, newStatus) => {
    const task = tasks.find((t) => t.id === taskId);
    if (!task || task.status === newStatus) return;

    const previous = tasks;
    setTasks(tasks.map((t) => (t.id === taskId ? { ...t, status: newStatus } : t)));
    setError("");
    try {
      const saved = await tasksApi.update(taskId, { status: newStatus });
      setTasks((current) => current.map((t) => (t.id === taskId ? saved : t)));
    } catch (err) {
      setTasks(previous); // undo the move if the server refused
      setError(`Could not move "${task.title}": ${err.message}`);
    }
  };

  if (tasks === null && !error) return <div className="page-loading">Loading your board…</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>My board</h1>
          <p className="muted">Drag a card to another column to update its status. Click a card for details.</p>
        </div>
      </div>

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
              tasks={(tasks || []).filter((t) => t.status === option.value)}
              onDropTask={moveTask}
              onOpen={setViewing}
            />
          ))}
        </div>
      )}

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
