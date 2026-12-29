/**
 * The task table with search, filters and sorting. Used in three places:
 *   - a project's page (projectId given)
 *   - "All Tasks" for admins
 *   - "My Tasks" for employees (the API only returns their own tasks)
 *
 * Admins get Edit / Delete buttons and the "✨ Quick add with AI" box;
 * everyone gets a status dropdown on each row and a CSV export button.
 * The table reloads by itself when the server says a task changed (live updates).
 */
import { useCallback, useEffect, useState } from "react";

import { projectsApi, tasksApi, usersApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { confettiFrom } from "../utils/effects.js";
import { PRIORITY_OPTIONS, STATUS_OPTIONS, formatDate } from "../utils/format.js";
import AiQuickAdd from "./AiQuickAdd.jsx";
import TaskDetailModal from "./TaskDetailModal.jsx";
import TaskFormModal from "./TaskFormModal.jsx";
import { EmptyState, ErrorBox, PriorityBadge, StatusBadge } from "./ui.jsx";

const PAGE_SIZE = 20;

// Default filter values. Empty strings are left out of the request (see toQuery in api/client.js).
const EMPTY_FILTERS = {
  search: "",
  status: "",
  priority: "",
  assignee_id: "",
  project_id: "", // only shown on the All/My Tasks page, not inside a project
  overdue_only: "", // "true" when the checkbox is ticked
  due_from: "", // yyyy-mm-dd
  due_to: "", // yyyy-mm-dd
  sort_by: "created_at",
  order: "desc",
};

// Table of tasks with its own filters, paging and dialogs.
// readOnly: the project is archived, so show tasks but hide every control that changes them.
export default function TaskList({ projectId = null, showProjectColumn = false, onChanged, readOnly = false }) {
  const { isAdmin } = useAuth();
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(0);
  const [result, setResult] = useState({ items: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [employees, setEmployees] = useState([]);
  const [projects, setProjects] = useState([]);
  const [editing, setEditing] = useState(null); // task being edited, or "new"
  const [draft, setDraft] = useState(null); // AI-filled values for a new task
  const [exporting, setExporting] = useState(false);
  const [viewing, setViewing] = useState(null); // task shown in the detail dialog

  // Employee names for the "Assignee" filter (admins only).
  useEffect(() => {
    if (isAdmin) usersApi.list({ role: "employee" }).then(setEmployees).catch(() => {});
  }, [isAdmin]);

  // Project names for the "Project" filter (not needed when we are already inside one project).
  useEffect(() => {
    if (!projectId) projectsApi.list().then(setProjects).catch(() => {});
  }, [projectId]);

  // Ask the API for the current page of tasks using the chosen filters.
  const loadTasks = useCallback(() => {
    setLoading(true);
    tasksApi
      .list({ ...filters, limit: PAGE_SIZE, offset: page * PAGE_SIZE }, projectId)
      .then((data) => {
        setResult(data);
        setError("");
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [filters, page, projectId]);

  // Small delay so typing in the search box doesn't send a request per key press.
  useEffect(() => {
    const timer = setTimeout(loadTasks, 250);
    return () => clearTimeout(timer);
  }, [loadTasks]);

  // Someone (maybe in another browser) changed a task: reload so the table stays current.
  useLiveEvent(["task_changed"], loadTasks);

  // The AI helper returned a draft: open the task form with it filled in.
  const openDraft = (aiDraft) => {
    setDraft(aiDraft);
    setEditing("new");
  };

  // Download the tasks matching the current filters as a CSV file.
  const exportCsv = async () => {
    setExporting(true);
    try {
      await tasksApi.exportCsv({ ...filters, project_id: projectId || filters.project_id });
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(false);
    }
  };

  // Returns a change handler for one filter, e.g. setFilter("status").
  const setFilter = (field) => (event) => {
    setFilters({ ...filters, [field]: event.target.value });
    setPage(0); // new filters → back to the first page
  };

  // The "Overdue only" checkbox: send "true" when ticked, nothing when not.
  const toggleOverdue = (event) => {
    setFilters({ ...filters, overdue_only: event.target.checked ? "true" : "" });
    setPage(0);
  };

  /** Refresh the table, and tell the parent page (e.g. to update project progress). */
  const refresh = () => {
    loadTasks();
    onChanged?.();
  };

  // Change a task's status straight from the table row (confetti when it's completed 🎉).
  const changeStatus = async (task, status, dropdown) => {
    try {
      await tasksApi.update(task.id, { status });
      if (status === "completed") confettiFrom(dropdown);
      refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  // Delete a task after the user confirms.
  const deleteTask = async (task) => {
    if (!window.confirm(`Delete task "${task.title}"? This cannot be undone.`)) return;
    try {
      await tasksApi.remove(task.id);
      refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const hasFilters = JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS);
  const lastPage = Math.max(0, Math.ceil(result.total / PAGE_SIZE) - 1);

  return (
    <section className="card">
      <div className="task-list-header">
        <h2>Tasks <span className="count">{result.total}</span></h2>
        <div className="header-actions">
          <button className="btn btn-small no-print" onClick={exportCsv} disabled={exporting} title="Download as CSV (opens in Excel)">
            {exporting ? "Exporting…" : "⬇ Export CSV"}
          </button>
          {isAdmin && !readOnly && (
            <button className="btn btn-primary" onClick={() => { setDraft(null); setEditing("new"); }}>+ New task</button>
          )}
        </div>
      </div>

      {isAdmin && !readOnly && <AiQuickAdd projectId={projectId} onDraft={openDraft} />}

      {/* ---------------- Search, filters and sorting ---------------- */}
      <div className="toolbar">
        <input className="search" placeholder="Search title or description…" value={filters.search} onChange={setFilter("search")} />
        <select value={filters.status} onChange={setFilter("status")} aria-label="Filter by status">
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select value={filters.priority} onChange={setFilter("priority")} aria-label="Filter by priority">
          <option value="">All priorities</option>
          {PRIORITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        {isAdmin && (
          <select value={filters.assignee_id} onChange={setFilter("assignee_id")} aria-label="Filter by employee">
            <option value="">All employees</option>
            <option value="0">Unassigned</option>
            {employees.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}
          </select>
        )}
        {!projectId && (
          <select value={filters.project_id} onChange={setFilter("project_id")} aria-label="Filter by project">
            <option value="">All projects</option>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        )}
        <label className="date-filter">
          Due from
          <input type="date" value={filters.due_from} max={filters.due_to || undefined} onChange={setFilter("due_from")} />
        </label>
        <label className="date-filter">
          to
          <input type="date" value={filters.due_to} min={filters.due_from || undefined} onChange={setFilter("due_to")} />
        </label>
        <label className="check-filter">
          <input type="checkbox" checked={filters.overdue_only === "true"} onChange={toggleOverdue} />
          Overdue only
        </label>
        <select value={`${filters.sort_by}:${filters.order}`} aria-label="Sort tasks"
          onChange={(e) => {
            const [sort_by, order] = e.target.value.split(":");
            setFilters({ ...filters, sort_by, order });
          }}>
          <option value="created_at:desc">Newest first</option>
          <option value="created_at:asc">Oldest first</option>
          <option value="priority:desc">Priority: high → low</option>
          <option value="priority:asc">Priority: low → high</option>
          <option value="due_date:asc">Due date: soonest</option>
        </select>
        {hasFilters && (
          <button className="btn btn-ghost" onClick={() => { setFilters(EMPTY_FILTERS); setPage(0); }}>Clear filters</button>
        )}
      </div>

      <ErrorBox message={error} />

      {/* ---------------- Table ---------------- */}
      {!loading && result.items.length === 0 ? (
        <EmptyState
          title={hasFilters ? "No tasks match these filters" : "No tasks yet"}
          hint={hasFilters ? "Try clearing the filters." : isAdmin && projectId ? "Add the first task to this project." : null}
        />
      ) : (
        <div className="table-wrap">
          <table className="table stagger-rows">
            <thead>
              <tr>
                <th>Task</th>
                {showProjectColumn && <th>Project</th>}
                {isAdmin && <th>Assignee</th>}
                <th>Priority</th>
                <th>Status</th>
                <th>Due</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {result.items.map((task) => (
                <tr key={task.id} className={task.is_overdue ? "row-overdue" : ""}>
                  <td>
                    <button className="link-btn" onClick={() => setViewing(task)}>{task.title}</button>
                  </td>
                  {showProjectColumn && <td className="muted">{task.project_name}</td>}
                  {isAdmin && <td>{task.assignee?.full_name ?? <span className="muted">Unassigned</span>}</td>}
                  <td><PriorityBadge priority={task.priority} /></td>
                  <td>
                    {/* Admins and the assigned employee can both change status right here. */}
                    <select className={`status-select status-${task.status}`} value={task.status} disabled={readOnly}
                      onChange={(e) => changeStatus(task, e.target.value, e.target)} aria-label="Change status">
                      {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  </td>
                  <td className={task.is_overdue ? "text-red" : ""}>
                    {formatDate(task.due_date)}{task.is_overdue && " · overdue"}
                  </td>
                  <td className="row-actions">
                    {isAdmin && !readOnly && (
                      <>
                        <button className="btn btn-small" onClick={() => setEditing(task)}>Edit</button>
                        <button className="btn btn-small btn-danger-ghost" onClick={() => deleteTask(task)}>Delete</button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* ---------------- Paging ---------------- */}
      {result.total > PAGE_SIZE && (
        <div className="pager">
          <button className="btn btn-small" disabled={page === 0} onClick={() => setPage(page - 1)}>← Previous</button>
          <span className="muted">Page {page + 1} of {lastPage + 1}</span>
          <button className="btn btn-small" disabled={page >= lastPage} onClick={() => setPage(page + 1)}>Next →</button>
        </div>
      )}

      {editing && (
        <TaskFormModal
          projectId={projectId}
          task={editing === "new" ? null : editing}
          draft={editing === "new" ? draft : null}
          onClose={() => { setEditing(null); setDraft(null); }}
          onSaved={() => { setEditing(null); setDraft(null); refresh(); }}
        />
      )}
      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </section>
  );
}
