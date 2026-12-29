/**
 * One issue: details, lifecycle buttons, assignment, discussion and history.
 *
 * The buttons come from `issue.allowed_next`, which the server works out for
 * this user (e.g. an assignee sees "Mark resolved" but not "Close"), so the UI
 * never offers a move the server would refuse.
 */
import { useCallback, useEffect, useState } from "react";

import { issuesApi, usersApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { SEVERITY_OPTIONS, formatDateTime, initials, issueActionLabel, timeAgo } from "../utils/format.js";
import { ErrorBox, IssueStatusBadge, Modal, SeverityBadge } from "./ui.jsx";

export default function IssueDetailModal({ issueId, onClose, onChanged }) {
  const { user, isAdmin } = useAuth();
  const [issue, setIssue] = useState(null);
  const [comments, setComments] = useState([]);
  const [history, setHistory] = useState([]);
  const [people, setPeople] = useState([]);
  const [note, setNote] = useState("");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    issuesApi.get(issueId).then(setIssue).catch((err) => setError(err.message));
    issuesApi.comments(issueId).then(setComments).catch(() => {});
    issuesApi.history(issueId).then(setHistory).catch(() => {});
  }, [issueId]);

  useEffect(load, [load]);
  useLiveEvent(["issue_changed"], (event) => event.issue_id === issueId && load());
  useEffect(() => {
    if (isAdmin) usersApi.list({ limit: 200 }).then((page) => setPeople((page.items || page).filter((u) => u.is_active))).catch(() => {});
  }, [isAdmin]);

  /** Run a change, then reload this issue and tell the list behind it. */
  const run = async (action) => {
    setBusy(true);
    setError("");
    try {
      await action();
      load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!issue) {
    return (
      <Modal title="Issue" onClose={onClose}>
        {error ? <ErrorBox message={error} /> : <p className="muted">Loading…</p>}
      </Modal>
    );
  }

  const canEdit = !issue.project_is_archived && (isAdmin || issue.reporter?.id === user.id);
  const readOnly = issue.allowed_next.length === 0 && !canEdit;

  return (
    <Modal title={issue.title} onClose={onClose} wide>
      <div className="detail-badges">
        <IssueStatusBadge status={issue.status} />
        <SeverityBadge severity={issue.severity} />
      </div>

      <dl className="detail-grid">
        <dt>Project</dt><dd>{issue.project_name}</dd>
        {issue.task_title && (<><dt>About task</dt><dd>{issue.task_title}</dd></>)}
        <dt>Raised by</dt><dd>{issue.reporter?.full_name ?? "Someone"} · {formatDateTime(issue.created_at)}</dd>
        <dt>Assigned to</dt>
        <dd>
          {isAdmin && canEdit ? (
            <select
              value={issue.assignee?.id ?? ""}
              disabled={busy}
              aria-label="Assign issue"
              onChange={(e) => run(() => issuesApi.update(issue.id, { assignee_id: e.target.value ? Number(e.target.value) : null }))}
            >
              <option value="">Unassigned</option>
              {people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </select>
          ) : (
            issue.assignee?.full_name ?? "Unassigned"
          )}
        </dd>
        <dt>Severity</dt>
        <dd>
          {canEdit ? (
            <select
              value={issue.severity}
              disabled={busy}
              aria-label="Change severity"
              onChange={(e) => run(() => issuesApi.update(issue.id, { severity: e.target.value }))}
            >
              {SEVERITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <SeverityBadge severity={issue.severity} />
          )}
        </dd>
        {issue.resolved_at && (<><dt>Resolved</dt><dd>{formatDateTime(issue.resolved_at)}</dd></>)}
        {issue.closed_at && (<><dt>Closed</dt><dd>{formatDateTime(issue.closed_at)}</dd></>)}
      </dl>

      <h3 className="section-title">Description</h3>
      <p className="description">{issue.description || <span className="muted">No description.</span>}</p>

      {/* ---------- Lifecycle: only the moves this user is allowed to make ---------- */}
      {issue.allowed_next.length > 0 && (
        <div className="issue-actions">
          <input
            placeholder="Optional note (added as a comment)…"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={2000}
          />
          {issue.allowed_next.map((next) => (
            <button
              key={next}
              className={`btn ${next === "resolved" || next === "closed" ? "btn-primary" : ""}`}
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await issuesApi.setStatus(issue.id, next, note.trim() || null);
                  setNote("");
                })
              }
            >
              {issueActionLabel(issue.status, next)}
            </button>
          ))}
        </div>
      )}
      {readOnly && <p className="muted small">You can follow this issue and comment, but not change its status.</p>}

      <ErrorBox message={error} />

      <h3 className="section-title">Discussion</h3>
      <div className="comments">
        {comments.map((c) => (
          <div key={c.id} className="comment">
            <span className="avatar avatar-small">{initials(c.author_name || "?")}</span>
            <div className="comment-main">
              <div className="comment-meta">
                <strong>{c.author_name || "Removed user"}</strong>
                <span className="muted small">{timeAgo(c.created_at)}</span>
              </div>
              <div className="comment-text">{c.body}</div>
            </div>
          </div>
        ))}
        {comments.length === 0 && <p className="muted small">No comments yet.</p>}
        {!issue.project_is_archived && (
          <form
            className="comment-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (!comment.trim()) return;
              run(async () => {
                await issuesApi.addComment(issue.id, comment.trim());
                setComment("");
              });
            }}
          >
            <textarea rows={2} maxLength={5000} placeholder="Write a comment…" value={comment} onChange={(e) => setComment(e.target.value)} />
            <button className="btn btn-primary btn-small" disabled={busy || !comment.trim()}>Comment</button>
          </form>
        )}
      </div>

      <h3 className="section-title">History</h3>
      <ul className="timeline">
        {history.map((entry) => (
          <li key={entry.id}>
            <span className="timeline-dot" />
            <div>
              <div>{entry.message}</div>
              <div className="muted small">{formatDateTime(entry.created_at)}</div>
            </div>
          </li>
        ))}
      </ul>

      {isAdmin && !issue.project_is_archived && (
        <div className="form-actions">
          <button
            className="btn btn-danger-ghost"
            onClick={() => {
              if (!window.confirm(`Delete the issue "${issue.title}"?`)) return;
              run(async () => {
                await issuesApi.remove(issue.id);
                onClose();
              });
            }}
          >
            Delete issue
          </button>
        </div>
      )}
    </Modal>
  );
}
