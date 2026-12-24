/**
 * Create or edit a task and assign it to an employee (admin only).
 * Pass `task` to edit; leave it out to create a new task in `projectId`.
 */
import { useEffect, useState } from "react";

import { tasksApi, usersApi } from "../api/index.js";
import { PRIORITY_OPTIONS, STATUS_OPTIONS } from "../utils/format.js";
import { ErrorBox, Modal } from "./ui.jsx";

// The dialog with the task form and the "Assign to" dropdown.
export default function TaskFormModal({ projectId, task, onClose, onSaved }) {
  const editing = Boolean(task);
  const [employees, setEmployees] = useState([]);
  const [form, setForm] = useState({
    title: task?.title ?? "",
    description: task?.description ?? "",
    status: task?.status ?? "todo",
    priority: task?.priority ?? "medium",
    assignee_id: task?.assignee?.id ?? "",
    due_date: task?.due_date ?? "",
  });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // Only active employees can be assigned work.
  useEffect(() => {
    usersApi.list({ role: "employee", active_only: true }).then(setEmployees).catch(() => setEmployees([]));
  }, []);

  // Returns a change handler for one form field, e.g. update("title").
  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  // Save the task: create it in the project, or update the existing one.
  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    const payload = {
      ...form,
      description: form.description || null,
      due_date: form.due_date || null,
      assignee_id: form.assignee_id ? Number(form.assignee_id) : null,
    };
    try {
      const saved = editing ? await tasksApi.update(task.id, payload) : await tasksApi.create(projectId, payload);
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? "Edit task" : "New task"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="form">
        <ErrorBox message={error} />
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
