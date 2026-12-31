/**
 * One project: details and progress, burndown chart, AI status summary,
 * and the task table. Everything reloads live when a task changes.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { aiApi, projectsApi } from "../api/index.js";
import { BurndownChart } from "../components/Charts.jsx";
import ProjectFormModal from "../components/ProjectFormModal.jsx";
import TaskList from "../components/TaskList.jsx";
import { ErrorBox, ProgressBar, ProjectStatusBadge } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { confettiRain } from "../utils/effects.js";
import { formatDate, formatDateTime } from "../utils/format.js";
import AttachmentsPanel from "../components/AttachmentsPanel.jsx";
import IssueList from "../components/IssueList.jsx";
import ProjectMembers from "../components/ProjectMembers.jsx";

/** "✨ AI summary" card: a written status update, generated when asked. */
function AiSummaryCard({ projectId }) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const generate = async () => {
    setLoading(true);
    setError("");
    try {
      setSummary(await aiApi.projectSummary(projectId));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="card">
      <div className="card-header">
        <h2>✨ AI status summary</h2>
        <button className={`btn btn-small no-print ${loading ? "shimmer" : ""}`} onClick={generate} disabled={loading}>
          {loading ? "Thinking…" : summary ? "Refresh" : "Generate"}
        </button>
      </div>
      <ErrorBox message={error} />
      {loading && !summary && (
        <div className="ai-thinking" aria-label="The AI is writing">
          <span /><span /><span />
        </div>
      )}
      {summary ? (
        <>
          <p className="ai-summary">{summary.summary}</p>
          <ul className="ai-highlights">
            {/* With the rules engine the summary is the first 3 facts, so only list the rest. */}
            {summary.highlights.slice(summary.source === "rules" ? 3 : 0).map((line) => <li key={line}>{line}</li>)}
          </ul>
          <p className="muted small">Written by {summary.source === "ollama" ? "a local LLM (Ollama)" : "the built-in rules"}.</p>
        </>
      ) : (
        !loading && <p className="muted">Click Generate for a quick written update you can paste into a stand-up or email.</p>
      )}
    </section>
  );
}

// Reads the project id from the URL (/projects/:projectId).
export default function ProjectDetailPage() {
  const { projectId } = useParams();
  const { isAdmin, panelPath } = useAuth();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [burndown, setBurndown] = useState(null);
  const lastProgress = useRef(null); // to notice the moment a project reaches 100%

  // Fetch the project with its latest task counts, and its burndown chart.
  const loadProject = useCallback(() => {
    projectsApi.get(projectId).then(setProject).catch((err) => setError(err.message));
    projectsApi.burndown(projectId).then(setBurndown).catch(() => setBurndown(null));
  }, [projectId]);

  useEffect(loadProject, [loadProject]);

  // Celebrate when the project goes from under 100% to 100% while you're looking at it.
  useEffect(() => {
    if (!project) return;
    if (lastProgress.current !== null && lastProgress.current < 100 && project.progress_percent === 100) {
      confettiRain(`${project.name} is complete! 🎉`);
    }
    lastProgress.current = project.progress_percent;
  }, [project]);
  useLiveEvent(["task_changed"], loadProject); // keep counts and chart current

  // Archive: confirm first, because the project becomes read-only.
  const archiveProject = async () => {
    const open = project.task_count - project.completed_count;
    const note = open ? ` Its ${open} open task(s) are kept but become read-only.` : "";
    if (!window.confirm(`Archive "${project.name}"?${note} You can restore it any time.`)) return;
    try {
      setProject({ ...project, ...(await projectsApi.archive(project.id)) });
    } catch (err) {
      setError(err.message);
    }
  };

  // Restore: back to the active list, editable again.
  const restoreProject = async () => {
    try {
      setProject({ ...project, ...(await projectsApi.restore(project.id)) });
    } catch (err) {
      setError(err.message);
    }
  };

  // Delete the project (and its tasks) after the user confirms.
  const deleteProject = async () => {
    const warning = project.task_count
      ? `Delete "${project.name}" and its ${project.task_count} task(s)? This cannot be undone.`
      : `Delete "${project.name}"?`;
    if (!window.confirm(warning)) return;
    try {
      await projectsApi.remove(project.id);
      navigate(`${panelPath}/projects`);
    } catch (err) {
      setError(err.message);
    }
  };

  if (error) return (<div><Link to={`${panelPath}/projects`} className="back-link">← Projects</Link><ErrorBox message={error} /></div>);
  if (!project) return <div className="page-loading">Loading project…</div>;

  return (
    <div>
      <Link to={`${panelPath}/projects`} className="back-link">← Projects</Link>

      <div className="page-header">
        <div>
          <div className="title-row">
            <h1>{project.name}</h1>
            <ProjectStatusBadge status={project.status} />
          </div>
          <p className="muted">{project.description || "No description"}</p>
        </div>
        <div className="header-actions">
          <Link className="btn" to={`${panelPath}/board?project=${project.id}`}>▥ Board</Link>
        </div>
        {isAdmin && (
          <div className="header-actions">
            {project.is_archived ? (
              <button className="btn btn-primary" onClick={restoreProject}>↩ Restore</button>
            ) : (
              <>
                <button className="btn" onClick={() => setEditing(true)}>Edit</button>
                <button className="btn" onClick={archiveProject}>🗄 Archive</button>
              </>
            )}
            <button className="btn btn-danger-ghost" onClick={deleteProject}>Delete</button>
          </div>
        )}
      </div>

      {/* Archived: say who and when, and that nothing can change until it's restored. */}
      {project.is_archived && (
        <div className="info-box archive-banner">
          🗄 <strong>Archived</strong> {formatDateTime(project.archived_at)}
          {project.archived_by && ` by ${project.archived_by.full_name}`}. This project is read-only: tasks are kept,
          but nothing can be added or changed{isAdmin ? " until you restore it." : "."}
        </div>
      )}

      <div className="card project-summary">
        <div><div className="summary-value">{project.task_count}</div><div className="muted small">Tasks</div></div>
        <div><div className="summary-value">{project.todo_count}</div><div className="muted small">To do</div></div>
        <div><div className="summary-value">{project.in_progress_count}</div><div className="muted small">In progress</div></div>
        <div><div className="summary-value">{project.review_count}</div><div className="muted small">In review</div></div>
        <div><div className="summary-value">{project.completed_count}</div><div className="muted small">Completed</div></div>
        <div><div className="summary-value">{project.member_count}</div><div className="muted small">Members</div></div>
        <div><div className="summary-value">{formatDate(project.deadline)}</div><div className="muted small">Deadline</div></div>
        <div className="summary-progress">
          <div className="muted small">{project.progress_percent}% complete</div>
          <ProgressBar percent={project.progress_percent} />
        </div>
      </div>

      <div className="grid-2">
        <section className="card">
          <div className="card-header"><h2>Burndown (last 30 days)</h2></div>
          {burndown ? <BurndownChart points={burndown.points} deadline={burndown.deadline} /> : <p className="muted">Loading chart…</p>}
        </section>
        <AiSummaryCard projectId={project.id} />
      </div>

      <ProjectMembers projectId={project.id} isAdmin={isAdmin} readOnly={project.is_archived} onChanged={loadProject} />

      <IssueList projectId={project.id} readOnly={project.is_archived} />

      <section className="card">
        <div className="card-header"><h2>Project files</h2></div>
        {/* Admins and project members can add files; everyone who sees the project can open them. */}
        <AttachmentsPanel owner={{ projectId: project.id }} canUpload readOnly={project.is_archived} />
      </section>

      {/* When a task changes, reload the project so the counts above stay correct. */}
      <TaskList projectId={project.id} onChanged={loadProject} readOnly={project.is_archived} />

      {editing && (
        <ProjectFormModal
          project={project}
          onClose={() => setEditing(false)}
          onSaved={(saved) => { setEditing(false); setProject(saved); }}
        />
      )}
    </div>
  );
}
