/**
 * Project list as cards with progress bars.
 * Admins can create projects; employees see only projects that contain their tasks.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { projectsApi } from "../api/index.js";
import ProjectFormModal from "../components/ProjectFormModal.jsx";
import { EmptyState, ErrorBox, ProgressBar, ProjectStatusBadge } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { PROJECT_STATUS_OPTIONS, formatDate } from "../utils/format.js";

// Project cards with search and a status filter.
export default function ProjectsPage() {
  const { isAdmin, panelPath } = useAuth();
  const [projects, setProjects] = useState(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [archived, setArchived] = useState(false); // false = active projects, true = the archive
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);

  // Fetch projects matching the current search and status filter.
  const loadProjects = useCallback(() => {
    projectsApi
      .list({ search, status, archived: archived || undefined })
      .then(setProjects)
      .catch((err) => setError(err.message));
  }, [search, status, archived]);

  // Wait 300 ms after typing stops before searching, instead of calling the API on every key press.
  useEffect(() => {
    const timer = setTimeout(loadProjects, 300);
    return () => clearTimeout(timer);
  }, [loadProjects]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isAdmin ? "Projects" : "My projects"}</h1>
          <p className="muted">{isAdmin ? "Every project in the company." : "Projects where you have tasks."}</p>
        </div>
        {isAdmin && <button className="btn btn-primary" onClick={() => setShowForm(true)}>+ New project</button>}
      </div>

      {/* Active / Archived switch */}
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={!archived} className={`tab ${!archived ? "tab-active" : ""}`} onClick={() => setArchived(false)}>
          Active
        </button>
        <button role="tab" aria-selected={archived} className={`tab ${archived ? "tab-active" : ""}`} onClick={() => setArchived(true)}>
          🗄 Archived
        </button>
      </div>

      <div className="toolbar">
        <input className="search" placeholder="Search projects…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {PROJECT_STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>

      <ErrorBox message={error} />

      {projects === null ? (
        <div className="page-loading">Loading projects…</div>
      ) : projects.length === 0 ? (
        <EmptyState
          title={archived ? "The archive is empty" : "No projects found"}
          hint={isAdmin ? "Create your first project to start adding tasks." : "You’ll see projects here once you’re assigned a task."}
        />
      ) : (
        <div className="project-grid stagger">
          {projects.map((project) => (
            <Link key={project.id} to={`${panelPath}/projects/${project.id}`} className="card project-card">
              <div className="project-card-top">
                <h3>{project.name}</h3>
                {project.is_archived ? <span className="badge badge-archived">Archived</span> : <ProjectStatusBadge status={project.status} />}
              </div>
              <p className="muted clamp-2">{project.description || "No description"}</p>
              <ProgressBar percent={project.progress_percent} />
              <div className="project-meta">
                <span>{project.completed_count}/{project.task_count} tasks done</span>
                <span>
                  {project.is_archived
                    ? `Archived ${formatDate(project.archived_at)}${project.archived_by ? ` by ${project.archived_by.full_name}` : ""}`
                    : `Due ${formatDate(project.deadline)}`}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {showForm && (
        <ProjectFormModal
          onClose={() => setShowForm(false)}
          onSaved={() => {
            setShowForm(false);
            loadProjects();
          }}
        />
      )}
    </div>
  );
}
