/**
 * Create or edit a task and assign it to an employee (admin only).
 *   - Pass `task` to edit an existing task.
 *   - Leave it out to create a new task in `projectId`.
 *   - Pass `draft` (from the AI helper) to start with its values filled in.
 *   - Without a `projectId` (e.g. on All Tasks), a Project dropdown is shown.
 *   - Under "Assign to", Kairo suggests the best people for this title (AssigneeSuggestions).
 */
import { useEffect, useState } from "react";

import { projectsApi, tasksApi, usersApi } from "../api/index.js";
import { PRIORITY_OPTIONS, STATUS_OPTIONS } from "../utils/format.js";
import AssigneeSuggestions from "./AssigneeSuggestions.jsx";
import { ErrorBox, Modal } from "./ui.jsx";

// The dialog with the task form and the "Assign to" dropdown.
export default function TaskFormModal({ projectId, task, draft, onClose, onSaved }) {
  const editing = Boolean(task);
  const needsProject = !editing && !projectId; // creating from a page that isn't one project's page
  const [employees, setEmployees] = useState([]);
  const [projects, setProjects] = useState([]);
  const [form, setForm] = useState({
    title: task?.title ?? draft?.title ?? "",
    description: task?.description ?? "",
    status: task?.status ?? "todo",
    priority: task?.priority ?? draft?.priority ?? "medium",
    assignee_id: task?.assignee?.id ?? draft?.assignee_id ?? "",
    due_date: task?.due_date ?? draft?.due_date ?? "",
    project_id: draft?.project_id ?? "",
  });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // Only active employees can be assigned work.
  useEffect(() => {
    usersApi.list({ role: "employee", active_only: true }).then(setEmployees).catch(() => setEmployees([]));
  }, []);

  // Projects to choose from, only when the task isn't being created inside a project.
  useEffect(() => {
    if (needsProject) projectsApi.list().then(setProjects).catch(() => setProjects([]));
  }, [needsProject]);

  // Returns a change handler for one form field, e.g. update("title").
  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  // Save the task: create it in the project, or update the existing one.
  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    const { project_id: chosenProject, ...fields } = form;
    const payload = {
      ...fields,
      description: form.description || null,
      due_date: form.due_date || null,
      assignee_id: form.assignee_id ? Number(form.assignee_id) : null,
    };
    try {
      const targetProject = projectId || Number(chosenProject);
      const saved = editing ? await tasksApi.update(task.id, payload) : await tasksApi.create(targetProject, payload);
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? "Edit task" : draft ? "✨ Check the AI draft" : "New task"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="form">
        <ErrorBox message={error} />
        {draft && (
          <p className="ai-note">
            Filled in by the AI helper ({draft.source === "ollama" ? "local LLM" : "built-in rules"}). Check it, then save.
          </p>
        )}
        {needsProject && (
          <label className="field">
            <span>Project *</span>
            <select value={form.project_id} onChange={update("project_id")} required>
              <option value="">Choose a project…</option>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </label>
        )}
        <label className="field">
          <span>Title *</span>
          <input value={form.title} onChange={update("title")} required minLength={2} maxLength={200} autoFocus />
        </label>
        <label className="field">
          <span>Description</span>
          <textarea rows={3} value={form.description} onChange={update("description")} maxLength={5000} />
        </label>
        <div className="form-row">
          <label className="field">
            <span>Assign to</span>
            <select value={form.assignee_id} onChange={update("assignee_id")}>
              <option value="">Unassigned</option>
              {employees.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.full_name}{person.job_title ? ` · ${person.job_title}` : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Due date</span>
            <input type="date" value={form.due_date} onChange={update("due_date")} />
          </label>
        </div>
        <AssigneeSuggestions
          title={form.title}
          projectId={projectId || task?.project_id || form.project_id}
          selectedId={form.assignee_id}
          onPick={(userId) => setForm((current) => ({ ...current, assignee_id: userId }))}
        />
        <div className="form-row">
          <label className="field">
            <span>Priority</span>
            <select value={form.priority} onChange={update("priority")}>
              {PRIORITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Status</span>
            <select value={form.status} onChange={update("status")}>
              {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
        </div>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : "Save task"}</button>
        </div>
      </form>
    </Modal>
  );
}
