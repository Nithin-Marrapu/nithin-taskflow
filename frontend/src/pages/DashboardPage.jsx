/**
 * Dashboard: totals, task status breakdown and workload per employee.
 * Admins see the whole company; employees see their own numbers.
 * A project dropdown narrows every number to one project.
 * Includes a weekly created-vs-completed chart, reloads live when tasks change,
 * and can be printed / saved as PDF.
 * ☀️ Morning brief: today's standup summary. Admins also see the cluster health card.
 */
import { useCallback, useEffect, useState } from "react";

import { dashboardApi, projectsApi } from "../api/index.js";
import { WeeklyBarChart } from "../components/Charts.jsx";
import ClusterHealthCard from "../components/ClusterHealthCard.jsx";
import { MorningBriefButton } from "../components/MorningBrief.jsx";
import { ErrorBox } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import useCountUp from "../utils/useCountUp.js";

/** One number card at the top of the dashboard. The number counts up when it changes. */
function StatCard({ label, value, tone = "" }) {
  const shown = useCountUp(value);
  return (
    <div className={`stat-card ${tone}`}>
      <div className="stat-value">{shown}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

/** A number that counts up (for use inside text). */
function CountUp({ value }) {
  return useCountUp(value);
}

/** A single bar split into To Do / In Progress / Review / Completed segments. */
function StackedBar({ todo, inProgress, review = 0, completed }) {
  const total = todo + inProgress + review + completed;
  if (total === 0) return <div className="stack-bar empty" />;
  // Each segment's width is its share of the total, as a percentage.
  const width = (count) => `${(count * 100) / total}%`;
  return (
    <div className="stack-bar">
      <div className="seg seg-completed" style={{ width: width(completed) }} title={`Completed: ${completed}`} />
      <div className="seg seg-review" style={{ width: width(review) }} title={`Review: ${review}`} />
      <div className="seg seg-in_progress" style={{ width: width(inProgress) }} title={`In progress: ${inProgress}`} />
      <div className="seg seg-todo" style={{ width: width(todo) }} title={`To do: ${todo}`} />
    </div>
  );
}

// Colour key shown under the bars.
function Legend() {
  return (
    <div className="legend">
      <span><i className="dot seg-completed" /> Completed</span>
      <span><i className="dot seg-review" /> Review</span>
      <span><i className="dot seg-in_progress" /> In progress</span>
      <span><i className="dot seg-todo" /> To do</span>
    </div>
  );
}

// Loads the summary (for all projects or one), then draws the cards and charts.
export default function DashboardPage() {
  const { user, isAdmin } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [projects, setProjects] = useState([]); // options for the project filter
  const [projectId, setProjectId] = useState(""); // "" = all projects
  const [trend, setTrend] = useState([]); // weekly chart data

  // Project names for the dropdown (employees only see projects they have tasks in).
  useEffect(() => {
    projectsApi.list().then(setProjects).catch(() => {});
  }, []);

  // Load the numbers and the weekly chart for the chosen project (or all).
  const load = useCallback(() => {
    setError("");
    dashboardApi.summary(projectId).then(setData).catch((err) => setError(err.message));
    dashboardApi.trends(projectId).then(setTrend).catch(() => setTrend([]));
  }, [projectId]);

  useEffect(load, [load]); // when the page opens or the project changes
  useLiveEvent(["task_changed"], load); // and whenever any task changes

  if (error) return <ErrorBox message={error} />;
  if (!data) return <div className="page-loading">Loading dashboard…</div>;

  const chosenProject = projects.find((p) => String(p.id) === projectId);

  // The widest workload bar = the busiest employee, so bars are comparable.
  const maxLoad = Math.max(1, ...data.tasks_by_employee.map((row) => row.total));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isAdmin ? "Team dashboard" : `Hi, ${user.full_name.split(" ")[0]}`}</h1>
          <p className="muted">
            {chosenProject
              ? `Numbers for ${chosenProject.name} only.`
              : isAdmin ? "How work is going across all projects." : "Your work at a glance."}
          </p>
        </div>
        <div className="toolbar toolbar-inline">
          <select value={projectId} onChange={(e) => setProjectId(e.target.value)} aria-label="Filter dashboard by project">
            <option value="">All projects</option>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
          {projectId && <button className="btn btn-ghost" onClick={() => setProjectId("")}>Clear</button>}
          <button className="btn no-print" onClick={() => window.print()} title="Print, or choose “Save as PDF” in the print dialog">
            🖨 Print / PDF
          </button>
          <MorningBriefButton />
        </div>
      </div>

      <div className="stat-grid stagger">
        <StatCard label={isAdmin ? "Projects" : "My projects"} value={data.total_projects} />
        <StatCard label={isAdmin ? "Total tasks" : "My tasks"} value={data.total_tasks} />
        <StatCard label="Completed" value={data.completed_tasks} tone="tone-green" />
        <StatCard label="In progress" value={data.in_progress_tasks} tone="tone-blue" />
        <StatCard label="In review" value={data.review_tasks} tone="tone-purple" />
        <StatCard label="Pending (to do)" value={data.todo_tasks} tone="tone-amber" />
        <StatCard label="Overdue" value={data.overdue_tasks} tone={data.overdue_tasks ? "tone-red" : ""} />
      </div>

      {isAdmin && !projectId && <ClusterHealthCard />}

      <div className="grid-2">
        <section className="card">
          <h2>Task status</h2>
          <div className="completion">
            <span className="completion-value"><CountUp value={data.completion_rate} />%</span>
            <span className="muted">of tasks completed</span>
          </div>
          <StackedBar todo={data.todo_tasks} inProgress={data.in_progress_tasks} review={data.review_tasks} completed={data.completed_tasks} />
          <Legend />
        </section>

        <section className="card">
          <h2>{isAdmin ? "Tasks by employee" : "My workload"}</h2>
          {data.tasks_by_employee.length === 0 ? (
            <p className="muted">No employees yet.</p>
          ) : (
            <div className="workload">
              {data.tasks_by_employee.map((row) => (
                <div key={row.user_id ?? "unassigned"} className="workload-row">
                  <div className="workload-name">{row.full_name}</div>
                  <div className="workload-bar" style={{ width: `${(row.total * 100) / maxLoad}%` }}>
                    <StackedBar todo={row.todo} inProgress={row.in_progress} review={row.review} completed={row.completed} />
                  </div>
                  <div className="workload-count">{row.total}</div>
                </div>
              ))}
            </div>
          )}
          <Legend />
        </section>
      </div>

      <section className="card">
        <h2>Created vs. completed (last 8 weeks)</h2>
        <WeeklyBarChart points={trend} wide />
      </section>
    </div>
  );
}
