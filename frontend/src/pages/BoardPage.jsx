/**
 * Kanban board (admins: "Board", employees: "My Board").
 *
 * Four columns: To Do → In Progress → Review → Completed.
 * - Drag a card to another column to change its status, or up/down inside a
 *   column to change its order. Both are saved on the server
 *   (PATCH /api/tasks/{id}/move), so everyone sees the same order.
 * - The card moves straight away ("optimistic update"); if the server
 *   refuses, the board goes back to how it was and shows why.
 * - Filters: project, assignee (admins) and priority are applied by the
 *   server; the search box filters the loaded cards instantly.
 * - Employees only ever get their own cards, and the server checks that
 *   again before accepting a move.
 *
 * Uses the browser's built-in drag-and-drop, so no extra library is needed.
 * Live: when someone else changes a task, the board reloads by itself.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { projectsApi, tasksApi, usersApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import { EmptyState, ErrorBox, PriorityBadge } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { confetti } from "../utils/effects.js";
import { PRIORITY_OPTIONS, formatDate } from "../utils/format.js";

// ---------------------------------------------------------------------------
// Pure helpers (no React): easy to read and to reason about.
// ---------------------------------------------------------------------------

/** Turn the API's columns into one flat list of cards (each card keeps its status). */
function flatten(board) {
  return board.columns.flatMap((column) => column.tasks);
}

/**
 * Move a card locally, exactly like the server will:
 * take it out, give it the new status, and put it above `beforeId` (or at the end).
 */
function moveLocally(cards, taskId, status, beforeId) {
  const card = cards.find((c) => c.id === taskId);
  const rest = cards.filter((c) => c.id !== taskId);
  const moved = { ...card, status };
  const index = beforeId ? rest.findIndex((c) => c.id === beforeId) : -1;
  if (index === -1) return [...rest, moved];
  return [...rest.slice(0, index), moved, ...rest.slice(index)];
}

/**
 * Which card is the mouse above? Returns that card's id, or null for "the bottom".
 * We compare the mouse with the middle of each card in the column.
 */
function cardBelowPointer(columnBody, pointerY, draggedId) {
  const cards = [...columnBody.querySelectorAll("[data-card-id]")].filter(
    (el) => Number(el.dataset.cardId) !== draggedId,
  );
  for (const el of cards) {
    const box = el.getBoundingClientRect();
    if (pointerY < box.top + box.height / 2) return Number(el.dataset.cardId);
  }
  return null;
}

/** True if a card matches the search box (title or description). */
function matchesSearch(card, search) {
  const text = search.trim().toLowerCase();
  return !text || `${card.title} ${card.description || ""}`.toLowerCase().includes(text);
}

// ---------------------------------------------------------------------------
// Components
// ---------------------------------------------------------------------------

/** One draggable card. */
function TaskCard({ task, onOpen, showAssignee, onDragStart, onDragEnd, isDragging }) {
  return (
    <div
      className={`board-card ${task.is_overdue ? "board-card-overdue" : ""} ${isDragging ? "is-dragging" : ""}`}
      data-card-id={task.id}
      draggable
      onDragStart={(event) => {
        event.dataTransfer.setData("text/plain", String(task.id));
        event.dataTransfer.effectAllowed = "move";
        onDragStart(task.id);
      }}
      onDragEnd={onDragEnd}
      onClick={() => onOpen(task)}
    >
      <div className="board-card-title">{task.title}</div>
      <div className="muted small">
        {task.project_name}
        {showAssignee && ` · ${task.assignee ? task.assignee.full_name : "Unassigned"}`}
      </div>
      <div className="board-card-footer">
        <PriorityBadge priority={task.priority} />
        <span className={`small ${task.is_overdue ? "text-red" : "muted"}`}>
          {task.due_date ? `Due ${formatDate(task.due_date)}` : "No due date"}
        </span>
      </div>
    </div>
  );
}

/** One column. While a card hovers over it, a line shows where it will land. */
function BoardColumn({ column, cards, draggedId, onDropCard, onOpen, showAssignee, onDragStart, onDragEnd }) {
  const [dropBefore, setDropBefore] = useState(undefined); // undefined = not hovering, null = bottom
  const bodyRef = useRef(null);

  // The browser only allows a drop if dragover calls preventDefault().
  const handleDragOver = (event) => {
    event.preventDefault();
    setDropBefore(cardBelowPointer(bodyRef.current, event.clientY, draggedId));
  };

  const handleDrop = (event) => {
    event.preventDefault();
    const taskId = Number(event.dataTransfer.getData("text/plain"));
    const beforeId = cardBelowPointer(bodyRef.current, event.clientY, taskId);
    setDropBefore(undefined);
    onDropCard(taskId, column.status, beforeId, { x: event.clientX, y: event.clientY });
  };

  const hovering = dropBefore !== undefined;
  return (
    <section
      className={`board-column column-${column.status} ${hovering ? "board-column-over" : ""}`}
      onDragOver={handleDragOver}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDropBefore(undefined);
      }}
      onDrop={handleDrop}
    >
      <header className="board-column-header">
        <span>{column.label}</span>
        <span className="count">{cards.length}</span>
      </header>
      <div className="board-column-body" ref={bodyRef}>
        {cards.map((task) => (
          <div key={task.id}>
            {hovering && dropBefore === task.id && <div className="drop-line" />}
            <TaskCard
              task={task}
              onOpen={onOpen}
              showAssignee={showAssignee}
              onDragStart={onDragStart}
              onDragEnd={onDragEnd}
              isDragging={draggedId === task.id}
            />
          </div>
        ))}
        {hovering && dropBefore === null && cards.length > 0 && <div className="drop-line" />}
        {cards.length === 0 && <div className="board-empty">Drop tasks here</div>}
      </div>
    </section>
  );
}

/** The page: filters on top, four columns below. */
export default function BoardPage() {
  const { isAdmin } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [columns, setColumns] = useState(null); // column titles from the server
  const [cards, setCards] = useState([]); // every card on the board, in board order
  const [projects, setProjects] = useState([]);
  const [people, setPeople] = useState([]);
  const [search, setSearch] = useState("");
  const [draggedId, setDraggedId] = useState(null);
  const [viewing, setViewing] = useState(null);
  const [error, setError] = useState("");

  // Filters live in the URL (?project=3&assignee=5&priority=high) so a board can be shared or bookmarked.
  const filters = {
    project_id: searchParams.get("project") || "",
    assignee_id: searchParams.get("assignee") || "",
    priority: searchParams.get("priority") || "",
  };
  const setFilter = (key) => (event) => {
    const next = new URLSearchParams(searchParams);
    if (event.target.value) next.set(key, event.target.value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  // Load the dropdown options once.
  useEffect(() => {
    projectsApi.list({ limit: 200 }).then((page) => setProjects(page.items || page)).catch(() => {});
    if (isAdmin) usersApi.list({ role: "employee", limit: 200 }).then((page) => setPeople(page.items || page)).catch(() => {});
  }, [isAdmin]);

  const filterKey = JSON.stringify(filters);
  const loadBoard = useCallback(() => {
    tasksApi
      .board(JSON.parse(filterKey))
      .then((board) => {
        setColumns(board.columns.map(({ status, label }) => ({ status, label })));
        setCards(flatten(board));
      })
      .catch((err) => setError(err.message));
  }, [filterKey]);

  useEffect(loadBoard, [loadBoard]);
  useLiveEvent(["task_changed"], loadBoard); // someone else changed a task

  /** A card was dropped: move it on screen first, then save; undo if the server says no. */
  const dropCard = async (taskId, status, beforeId, dropPoint) => {
    const card = cards.find((c) => c.id === taskId);
    if (!card) return;
    // Order only makes sense inside one project: across projects, drop at the bottom.
    const before = cards.find((c) => c.id === beforeId);
    const safeBeforeId = before && before.project_id === card.project_id ? beforeId : null;

    const previous = cards;
    setCards(moveLocally(cards, taskId, status, safeBeforeId));
    setError("");
    try {
      await tasksApi.move(taskId, { status, before_task_id: safeBeforeId });
      if (status === "completed" && card.status !== "completed") confetti(dropPoint.x, dropPoint.y); // 🎉
    } catch (err) {
      setCards(previous); // the server refused: put everything back
      setError(`Could not move "${card.title}": ${err.message}`);
    }
  };

  if (columns === null && !error) return <div className="page-loading">Loading the board…</div>;

  const visible = cards.filter((c) => matchesSearch(c, search));
  const hasFilters = Boolean(search || filters.project_id || filters.assignee_id || filters.priority);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isAdmin ? "Board" : "My board"}</h1>
          <p className="muted">
            Drag a card to another column to change its status, or up and down to change its order. Click a card for details.
          </p>
        </div>
      </div>

      {/* ---------------- Filters ---------------- */}
      <div className="toolbar">
        <input className="search" placeholder="Search cards…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <select value={filters.project_id} onChange={setFilter("project")} aria-label="Filter by project">
          <option value="">All projects</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        {isAdmin && (
          <select value={filters.assignee_id} onChange={setFilter("assignee")} aria-label="Filter by assignee">
            <option value="">Everyone</option>
            <option value="0">Unassigned</option>
            {people.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </select>
        )}
        <select value={filters.priority} onChange={setFilter("priority")} aria-label="Filter by priority">
          <option value="">All priorities</option>
          {PRIORITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        {hasFilters && (
          <button
            className="btn btn-ghost"
            onClick={() => {
              setSearch("");
              setSearchParams({}, { replace: true });
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      <ErrorBox message={error} />

      {columns && cards.length === 0 && !hasFilters ? (
        <EmptyState
          title={isAdmin ? "No tasks yet" : "No tasks assigned to you yet"}
          hint={isAdmin ? "Create tasks inside a project and they appear here." : "When an admin assigns you a task, it appears here."}
        />
      ) : (
        <div className="board board-4">
          {(columns || []).map((column) => (
            <BoardColumn
              key={column.status}
              column={column}
              cards={visible.filter((c) => c.status === column.status)}
              draggedId={draggedId}
              onDropCard={dropCard}
              onOpen={setViewing}
              showAssignee={isAdmin}
              onDragStart={setDraggedId}
              onDragEnd={() => setDraggedId(null)}
            />
          ))}
        </div>
      )}

      {viewing && (
        <TaskDetailModal
          task={viewing}
          onClose={() => {
            setViewing(null);
            loadBoard();
          }}
        />
      )}
    </div>
  );
}
