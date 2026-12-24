/** Admin page: add people, edit them, and deactivate or reactivate accounts. */
import { useCallback, useEffect, useState } from "react";

import { usersApi } from "../api/index.js";
import { EmptyState, ErrorBox, Modal } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { formatDate, initials } from "../utils/format.js";

/** Add or edit a person. Password is required for new people, optional when editing. */
function EmployeeFormModal({ person, onClose, onSaved }) {
  const editing = Boolean(person);
  const [form, setForm] = useState({
    full_name: person?.full_name ?? "",
    email: person?.email ?? "",
    job_title: person?.job_title ?? "",
    role: person?.role ?? "employee",
    password: "",
  });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // Returns a change handler for one form field, e.g. update("email").
  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  // Save the person: create a new account or update the existing one.
  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    const payload = { ...form, job_title: form.job_title || null };
    if (editing && !payload.password) delete payload.password; // keep the current password
    try {
      const saved = editing ? await usersApi.update(person.id, payload) : await usersApi.create(payload);
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? "Edit person" : "Add employee"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="form">
        <ErrorBox message={error} />
        <div className="form-row">
          <label className="field">
            <span>Full name *</span>
            <input value={form.full_name} onChange={update("full_name")} required minLength={2} autoFocus />
          </label>
          <label className="field">
            <span>Job title</span>
            <input value={form.job_title} onChange={update("job_title")} placeholder="e.g. Backend Developer" />
          </label>
        </div>
        <label className="field">
          <span>Email *</span>
          <input type="email" value={form.email} onChange={update("email")} required />
        </label>
        <div className="form-row">
          <label className="field">
            <span>{editing ? "New password (optional)" : "Password *"}</span>
            <input type="password" value={form.password} onChange={update("password")} minLength={8} required={!editing} />
          </label>
          <label className="field">
            <span>Role</span>
            <select value={form.role} onChange={update("role")}>
              <option value="employee">Employee</option>
              <option value="admin">Admin</option>
            </select>
          </label>
        </div>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : "Save"}</button>
        </div>
      </form>
    </Modal>
  );
}

// Table of everyone, with add, edit and deactivate actions.
export default function EmployeesPage() {
  const { user: me } = useAuth();
  const [people, setPeople] = useState(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null); // person being edited, or "new"

  // Fetch all users (admins and employees, active and deactivated).
  const loadPeople = useCallback(() => {
    usersApi.list().then(setPeople).catch((err) => setError(err.message));
  }, []);

  useEffect(loadPeople, [loadPeople]);

  // Deactivate an active person, or reactivate a deactivated one.
  const toggleActive = async (person) => {
    const action = person.is_active ? "Deactivate" : "Reactivate";
    if (!window.confirm(`${action} ${person.full_name}?`)) return;
    try {
      await (person.is_active ? usersApi.deactivate(person.id) : usersApi.update(person.id, { is_active: true }));
      loadPeople();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Employees</h1>
          <p className="muted">People who can be assigned tasks. Deactivated people keep their history.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setEditing("new")}>+ Add employee</button>
      </div>

      <ErrorBox message={error} />

      {people === null ? (
        <div className="page-loading">Loading…</div>
      ) : people.length === 0 ? (
        <EmptyState title="No people yet" />
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Joined</th><th aria-label="Actions" /></tr>
              </thead>
              <tbody>
                {people.map((person) => (
                  <tr key={person.id} className={person.is_active ? "" : "row-inactive"}>
                    <td>
                      <div className="person">
                        <span className="avatar avatar-small">{initials(person.full_name)}</span>
                        <div>
                          <div>{person.full_name}</div>
                          <div className="muted small">{person.job_title || "—"}</div>
                        </div>
                      </div>
                    </td>
                    <td>{person.email}</td>
                    <td><span className={`badge role-${person.role}`}>{person.role}</span></td>
                    <td>{person.is_active ? "Active" : <span className="muted">Deactivated</span>}</td>
                    <td className="muted">{formatDate(person.created_at)}</td>
                    <td className="row-actions">
                      <button className="btn btn-small" onClick={() => setEditing(person)}>Edit</button>
                      {person.id !== me.id && (
                        <button className="btn btn-small btn-danger-ghost" onClick={() => toggleActive(person)}>
                          {person.is_active ? "Deactivate" : "Reactivate"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {editing && (
        <EmployeeFormModal
          person={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); loadPeople(); }}
        />
      )}
    </div>
  );
}
