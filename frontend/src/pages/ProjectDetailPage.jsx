/** One project: its details and progress, plus its task table. */
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { projectsApi } from "../api/index.js";
import ProjectFormModal from "../components/ProjectFormModal.jsx";
import TaskList from "../components/TaskList.jsx";
import { ErrorBox, ProgressBar, ProjectStatusBadge } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { formatDate } from "../utils/format.js";

// Reads the project id from the URL (/projects/:projectId).
export default function ProjectDetailPage() {
  const { projectId } = useParams();
  const { isAdmin, panelPath } = useAuth();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);

  // Fetch the project with its latest task counts.
  const loadProject = useCallback(() => {
    projectsApi.get(projectId).then(setProject).catch((err) => setError(err.message));
  }, [projectId]);

  useEffect(loadProject, [loadProject]);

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
        {isAdmin && (
          <div className="header-actions">
            <button className="btn" onClick={() => setEditing(true)}>Edit</button>
            <button className="btn btn-danger-ghost" onClick={deleteProject}>Delete</button>
          </div>
        )}
      </div>

      <div className="card project-summary">
        <div><div className="summary-value">{project.task_count}</div><div className="muted small">Tasks</div></div>
        <div><div className="summary-value">{project.todo_count}</div><div className="muted small">To do</div></div>
        <div><div className="summary-value">{project.in_progress_count}</div><div className="muted small">In progress</div></div>
        <div><div className="summary-value">{project.completed_count}</div><div className="muted small">Completed</div></div>
        <div><div className="summary-value">{formatDate(project.deadline)}</div><div className="muted small">Deadline</div></div>
        <div className="summary-progress">
          <div className="muted small">{project.progress_percent}% complete</div>
          <ProgressBar percent={project.progress_percent} />
        </div>
      </div>

      {/* When a task changes, reload the project so the counts above stay correct. */}
      <TaskList projectId={project.id} onChanged={loadProject} />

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
