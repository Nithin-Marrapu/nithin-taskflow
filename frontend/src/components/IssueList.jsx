/**
 * A list of issues with status chips, filters and a "Report issue" button.
 *
 * Used twice:
 *   - the Issues page (all projects the user can see): pass no projectId
 *   - inside a project page: pass projectId (and readOnly when it's archived)
 * Opening a row shows IssueDetailModal. The list reloads live when any issue changes.
 */
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { issuesApi, projectsApi, tasksApi, usersApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { ISSUE_STATUS_OPTIONS, SEVERITY_OPTIONS, timeAgo } from "../utils/format.js";
import IssueDetailModal from "./IssueDetailModal.jsx";
import { EmptyState, ErrorBox, IssueStatusBadge, Modal, SeverityBadge } from "./ui.jsx";

/** The "Report an issue" form. */
function IssueFormModal({ projectId, onClose, onSaved }) {
  const { isAdmin } = useAuth();
  const [projects, setProjects] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [people, setPeople] = useState([]);
  const [form, setForm] = useState({
    project_id: projectId || "",
    title: "",
    description: "",
    severity: "medium",
    task_id: "",
    assignee_id: "",
  });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  // Projects to choose from (only when not already inside one), and people for admins.
  useEffect(() => {
    if (!projectId) projectsApi.list().then(setProjects).catch(() => {});
    if (isAdmin) usersApi.list({ limit: 200 }).then((page) => setPeople((page.items || page).filter((u) => u.is_active))).catch(() => {});
  }, [projectId, isAdmin]);

  // Tasks of the chosen project, so the issue can point at one.
  useEffect(() => {
    if (!form.project_id) return setTasks([]);
    tasksApi
      .list({ limit: 200 }, form.project_id)
      .then((page) => setTasks(page.items || []))
      .catch(() => setTasks([]));
  }, [form.project_id]);

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const saved = await issuesApi.create(form.project_id, {
        title: form.title,
        description: form.description || null,
        severity: form.severity,
        task_id: form.task_id ? Number(form.task_id) : null,
        assignee_id: form.assignee_id ? Number(form.assignee_id) : null,
      });
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Modal title="Report an issue" onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {!projectId && (
          <label>
            Project
            <select required value={form.project_id} onChange={set("project_id")}>
              <option value="">Choose a project…</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
        )}
        <label>
          What's wrong?
          <input required minLength={3} maxLength={200} value={form.title} onChange={set("title")} placeholder="e.g. Login page crashes on Safari" />
        </label>
        <label>
          Details
          <textarea rows={4} maxLength={5000} value={form.description} onChange={set("description")} placeholder="Steps to reproduce, what you expected, what happened" />
        </label>
        <div className="form-row">
          <label>
            Severity
            <select value={form.severity} onChange={set("severity")}>
              {SEVERITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
          <label>
            About task (optional)
            <select value={form.task_id} onChange={set("task_id")} disabled={!form.project_id}>
              <option value="">None</option>
              {tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </select>
          </label>
        </div>
        {isAdmin && (
          <label>
            Assign to (optional)
            <select value={form.assignee_id} onChange={set("assignee_id")}>
              <option value="">Nobody yet</option>
              {people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </select>
          </label>
        )}
        <ErrorBox message={error} />
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : "Report issue"}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function IssueList({ projectId = null, readOnly = false }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [result, setResult] = useState(null);
  const [status, setStatus] = useState(""); // "" = all
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  const [reporting, setReporting] = useState(false);
  const [error, setError] = useState("");
  // ?issue=12 in the URL opens that issue (used by notifications and links).
  const openId = Number(searchParams.get("issue")) || null;
  const openIssue = (id) => {
    const next = new URLSearchParams(searchParams);
    if (id) next.set("issue", id);
    else next.delete("issue");
    setSearchParams(next, { replace: true });
  };

  const load = useCallback(() => {
    const filters = { status, severity, search };
    const call = projectId ? issuesApi.forProject(projectId, filters) : issuesApi.list(filters);
    call.then(setResult).catch((err) => setError(err.message));
  }, [projectId, status, severity, search]);

  useEffect(() => {
    const timer = setTimeout(load, 250); // wait for typing to stop
    return () => clearTimeout(timer);
  }, [load]);
  useLiveEvent(["issue_changed"], load);

  const counts = result?.counts || {};
  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <section className={projectId ? "card" : ""}>
      <div className="card-header">
        <h2>Issues {result && <span className="count">{total}</span>}</h2>
        {!readOnly && <button className="btn btn-primary" onClick={() => setReporting(true)}>+ Report issue</button>}
      </div>

      {/* Status chips with counts */}
      <div className="chip-row">
        <button className={`filter-chip ${status === "" ? "is-active" : ""}`} onClick={() => setStatus("")}>
          All <span className="chip-count">{total}</span>
        </button>
        {ISSUE_STATUS_OPTIONS.map((o) => (
          <button key={o.value} className={`filter-chip ${status === o.value ? "is-active" : ""}`} onClick={() => setStatus(o.value)}>
            {o.label} <span className="chip-count">{counts[o.value] ?? 0}</span>
          </button>
        ))}
      </div>

      <div className="toolbar">
        <input className="search" placeholder="Search issues…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Filter by severity">
          <option value="">All severities</option>
          {SEVERITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>

      <ErrorBox message={error} />

      {result === null ? (
        <p className="muted">Loading issues…</p>
      ) : result.items.length === 0 ? (
        <EmptyState title="No issues here" hint={readOnly ? null : "Found a problem? Report it so someone can fix it."} />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Issue</th>
                {!projectId && <th>Project</th>}
                <th>Severity</th>
                <th>Status</th>
                <th>Assigned to</th>
                <th>Raised</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((issue) => (
                <tr key={issue.id} className={issue.is_open ? "" : "row-done"}>
                  <td>
                    <button className="link-btn" onClick={() => openIssue(issue.id)}>{issue.title}</button>
                    {issue.task_title && <div className="muted small">Task: {issue.task_title}</div>}
                  </td>
                  {!projectId && <td className="muted">{issue.project_name}</td>}
                  <td><SeverityBadge severity={issue.severity} /></td>
                  <td><IssueStatusBadge status={issue.status} /></td>
                  <td>{issue.assignee?.full_name ?? <span className="muted">Unassigned</span>}</td>
                  <td className="muted small">{issue.reporter?.full_name ?? "Someone"} · {timeAgo(issue.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {reporting && (
        <IssueFormModal
          projectId={projectId}
          onClose={() => setReporting(false)}
          onSaved={(saved) => {
            setReporting(false);
            load();
            openIssue(saved.id);
          }}
        />
      )}
      {openId && <IssueDetailModal issueId={openId} onClose={() => openIssue(null)} onChanged={load} />}
    </section>
  );
}
