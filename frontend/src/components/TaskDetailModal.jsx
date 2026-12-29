/**
 * One task: its details, Nutanix runbooks, the comment thread (with @mentions) and its full history.
 *
 * New comments from other people appear by themselves: the server pushes a
 * "comment" event and this dialog reloads the thread.
 */
import { useCallback, useEffect, useState } from "react";

import { infraApi, tasksApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { formatDate, formatDateTime, initials, timeAgo } from "../utils/format.js";
import { ErrorBox, Modal, PriorityBadge, StatusBadge } from "./ui.jsx";
import AttachmentsPanel from "./AttachmentsPanel.jsx";

// Splits "hi @ravi, see this" into text and @mention pieces (same rule as the backend).
const MENTION_SPLIT = /(@[A-Za-z0-9._-]+)/g;

/** Show a comment's text with @mentions highlighted. */
function CommentText({ body }) {
  return (
    <p className="comment-body">
      {body.split(MENTION_SPLIT).map((piece, index) =>
        piece.startsWith("@") ? <span key={index} className="mention">{piece}</span> : piece,
      )}
    </p>
  );
}

/** The discussion: list of comments plus a box to write a new one. */
function Comments({ taskId, onPosted }) {
  const [comments, setComments] = useState([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    tasksApi.comments(taskId).then(setComments).catch(() => setComments([]));
  }, [taskId]);

  useEffect(load, [load]);
  // Someone else commented on this task: reload the thread.
  useLiveEvent(["comment"], (event) => event.task_id === taskId && load());

  const send = async (event) => {
    event.preventDefault();
    if (!draft.trim()) return;
    setSending(true);
    setError("");
    try {
      await tasksApi.addComment(taskId, draft.trim());
      setDraft("");
      load();
      onPosted?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  // Ctrl+Enter (or Cmd+Enter on a Mac) sends, like in chat apps.
  const sendOnCtrlEnter = (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) send(event);
  };

  return (
    <div className="comments">
      {comments.map((comment) => (
        <div key={comment.id} className="comment">
          <span className="avatar avatar-small">{initials(comment.author_name || "?")}</span>
          <div className="comment-main">
            <div className="comment-meta">
              <strong>{comment.author_name || "Removed user"}</strong>
              <span className="muted small">{timeAgo(comment.created_at)}</span>
            </div>
            <CommentText body={comment.body} />
          </div>
        </div>
      ))}
      {comments.length === 0 && <p className="muted small">No comments yet. Start the discussion.</p>}

      <form className="comment-form" onSubmit={send}>
        <ErrorBox message={error} />
        <textarea
          rows={2}
          maxLength={2000}
          placeholder="Write a comment… use @name to mention someone (Ctrl+Enter to send)"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={sendOnCtrlEnter}
        />
        <button className="btn btn-primary btn-small" disabled={sending || !draft.trim()}>
          {sending ? "Sending…" : "Comment"}
        </button>
      </form>
    </div>
  );
}

/**
 * "Run runbook": pick a Nutanix Self-Service runbook, fill in its inputs, run it.
 * The result is posted as a comment on the task (so the whole team sees what was done).
 */
function RunbookRunner({ taskId }) {
  const [runbooks, setRunbooks] = useState([]);
  const [chosenId, setChosenId] = useState("");
  const [values, setValues] = useState({}); // input name → value, e.g. {vm_name: "web-01"}
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    infraApi.runbooks().then(setRunbooks).catch(() => setRunbooks([]));
  }, []);

  const chosen = runbooks.find((r) => r.id === chosenId);

  const run = async (event) => {
    event.preventDefault();
    setRunning(true);
    setError("");
    setResult(null);
    try {
      setResult(await infraApi.runRunbook(taskId, chosenId, values));
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  if (runbooks.length === 0) return null;
  return (
    <form className="runbook-runner" onSubmit={run}>
      <select value={chosenId} onChange={(e) => { setChosenId(e.target.value); setValues({}); setResult(null); }} aria-label="Choose a runbook">
        <option value="">Choose a runbook…</option>
        {runbooks.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
      </select>
      {chosen?.variables.map((name) => (
        <input
          key={name}
          placeholder={name}
          value={values[name] ?? ""}
          onChange={(e) => setValues({ ...values, [name]: e.target.value })}
          aria-label={name}
        />
      ))}
      <button className={`btn btn-primary btn-small ${running ? "shimmer" : ""}`} disabled={!chosenId || running}>
        {running ? "Running…" : "▶ Run"}
      </button>
      {chosen?.description && <div className="muted small runbook-desc">{chosen.description}</div>}
      <ErrorBox message={error} />
      {result && <div className={`runbook-result ${result.ok ? "ok" : "bad"}`}>{result.ok ? "✅" : "⚠️"} {result.summary}</div>}
    </form>
  );
}

// Shows the task's details, comments and history.
export default function TaskDetailModal({ task, onClose }) {
  const { user, isAdmin } = useAuth();
  const canRunRunbooks = isAdmin || task.assignee?.id === user.id;
  const [activity, setActivity] = useState([]);

  const loadActivity = useCallback(() => {
    tasksApi.activity(task.id).then(setActivity).catch(() => setActivity([]));
  }, [task.id]);

  useEffect(loadActivity, [loadActivity]);

  return (
    <Modal title={task.title} onClose={onClose} wide>
      <div className="detail-badges">
        <StatusBadge status={task.status} />
        <PriorityBadge priority={task.priority} />
        {task.is_overdue && <span className="badge overdue">Overdue</span>}
      </div>

      <dl className="detail-grid">
        <dt>Project</dt><dd>{task.project_name}</dd>
        <dt>Assigned to</dt><dd>{task.assignee?.full_name ?? "Unassigned"}</dd>
        <dt>Due date</dt><dd>{formatDate(task.due_date)}</dd>
        <dt>Created</dt><dd>{formatDateTime(task.created_at)}</dd>
        {task.completed_at && (<><dt>Completed</dt><dd>{formatDateTime(task.completed_at)}</dd></>)}
      </dl>

      <h3 className="section-title">Description</h3>
      <p className="description">{task.description || <span className="muted">No description.</span>}</p>

      {canRunRunbooks && (
        <>
          <h3 className="section-title">Nutanix runbooks</h3>
          <RunbookRunner taskId={task.id} />
        </>
      )}

      {task.project_is_archived && (
        <div className="info-box">🗄 This task's project is archived, so the task is read-only.</div>
      )}

      <h3 className="section-title">Files</h3>
      {/* Admins and the person the task is assigned to can add files. */}
      <AttachmentsPanel
        owner={{ taskId: task.id }}
        canUpload={isAdmin || task.assignee?.id === user.id}
        readOnly={task.project_is_archived}
        onChanged={loadActivity}
      />

      <h3 className="section-title">Comments</h3>
      <Comments taskId={task.id} onPosted={loadActivity} />

      <h3 className="section-title">History</h3>
      <ul className="timeline">
        {activity.map((entry) => (
          <li key={entry.id}>
            <span className="timeline-dot" />
            <div>
              <div>{entry.message}</div>
              <div className="muted small">{formatDateTime(entry.created_at)}</div>
            </div>
          </li>
        ))}
        {activity.length === 0 && <li className="muted">No history yet.</li>}
      </ul>
    </Modal>
  );
}
