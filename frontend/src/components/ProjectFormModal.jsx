/** Create or edit a project (admin). Pass `project` to edit, leave it out to create. */
import { useState } from "react";

import { projectsApi } from "../api/index.js";
import { PROJECT_STATUS_OPTIONS } from "../utils/format.js";
import { ErrorBox, Modal } from "./ui.jsx";

// The dialog with the project form.
export default function ProjectFormModal({ project, onClose, onSaved }) {
  const editing = Boolean(project);
  const [form, setForm] = useState({
    name: project?.name ?? "",
    description: project?.description ?? "",
    status: project?.status ?? "active",
    deadline: project?.deadline ?? "",
  });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // Returns a change handler for one form field, e.g. update("name").
  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  // Save the project: create a new one or update the existing one.
  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    // Send empty optional fields as null so the API stores "no value".
    const payload = { ...form, description: form.description || null, deadline: form.deadline || null };
    try {
      const saved = editing ? await projectsApi.update(project.id, payload) : await projectsApi.create(payload);
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? "Edit project" : "New project"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="form">
        <ErrorBox message={error} />
        <label className="field">
          <span>Name *</span>
          <input value={form.name} onChange={update("name")} required minLength={2} maxLength={150} autoFocus />
        </label>
        <label className="field">
          <span>Description</span>
          <textarea rows={3} value={form.description} onChange={update("description")} maxLength={2000} />
        </label>
        <div className="form-row">
          <label className="field">
            <span>Status</span>
            <select value={form.status} onChange={update("status")}>
              {PROJECT_STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Deadline</span>
            <input type="date" value={form.deadline} onChange={update("deadline")} />
          </label>
        </div>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : "Save project"}</button>
        </div>
      </form>
    </Modal>
  );
}
