/**
 * Members card on the project page.
 *
 * Shows everyone who can see the project (besides admins):
 *   - people an admin added here ("Added by …"), who admins can remove
 *   - employees with a task in the project ("Has tasks"), who stay members through their tasks
 *
 * Admins get a dropdown to add an employee. Added people can then open the project
 * and see (and add) its files and issues, even before they get a task.
 */

import { useCallback, useEffect, useState } from "react";

import { projectsApi, usersApi } from "../api/index.js";
import { initials } from "../utils/format.js";
import { ErrorBox } from "./ui.jsx";

export default function ProjectMembers({ projectId, isAdmin, readOnly, onChanged }) {
  const [members, setMembers] = useState([]);
  const [employees, setEmployees] = useState([]); // admins only: who can be added
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Load the member list (everyone who can see the project may view it).
  const loadMembers = useCallback(async () => {
    try {
      setMembers(await projectsApi.members(projectId));
    } catch (err) {
      setError(err.message);
    }
  }, [projectId]);

  useEffect(() => {
    loadMembers();
  }, [loadMembers]);

  // Admins need the list of active employees for the "Add" dropdown.
  useEffect(() => {
    if (!isAdmin) return;
    usersApi.list({ role: "employee", active_only: true }).then(setEmployees).catch(() => setEmployees([]));
  }, [isAdmin]);

  // Run an add/remove call, then show the new list the server sends back.
  const change = async (call) => {
    setBusy(true);
    setError("");
    try {
      setMembers(await call());
      onChanged?.(); // lets the page refresh its member count
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const addMember = (event) => {
    event.preventDefault();
    if (!selected) return;
    change(() => projectsApi.addMember(projectId, Number(selected))).then(() => setSelected(""));
  };

  const removeMember = (member) => {
    if (!window.confirm(`Remove ${member.user.full_name} from this project?`)) return;
    change(() => projectsApi.removeMember(projectId, member.user.id));
  };

  // Only people who aren't already in the list can be added.
  const memberIds = new Set(members.map((m) => m.user.id));
  const addable = employees.filter((e) => !memberIds.has(e.id));

  return (
    <section className="card">
      <div className="card-header">
        <h2>Members <span className="muted small">({members.length})</span></h2>
      </div>
      <ErrorBox message={error} />

      {isAdmin && !readOnly && (
        <form className="member-add" onSubmit={addMember}>
          <select value={selected} onChange={(e) => setSelected(e.target.value)} disabled={busy} aria-label="Employee to add">
            <option value="">Add a person…</option>
            {addable.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name}{e.job_title ? ` · ${e.job_title}` : ""}
              </option>
            ))}
          </select>
          <button className="btn btn-primary" type="submit" disabled={!selected || busy}>Add</button>
        </form>
      )}

      {members.length === 0 ? (
        <p className="muted small">
          No members yet.{isAdmin ? " Add people so they can see this project's files and issues." : ""}
        </p>
      ) : (
        <ul className="member-list">
          {members.map((m) => (
            <li key={m.user.id}>
              <span className="avatar avatar-small">{initials(m.user.full_name)}</span>
              <div className="member-info">
                <strong>{m.user.full_name}</strong>
                <span className="muted small">
                  {m.job_title || "Employee"}
                  {m.added_at && ` · Added${m.added_by ? ` by ${m.added_by.full_name}` : ""}`}
                  {m.via_task && " · Has tasks"}
                </span>
              </div>
              {/* Only added people can be removed; task assignees stay members through their tasks. */}
              {isAdmin && !readOnly && m.added_at && (
                <button className="btn btn-small" onClick={() => removeMember(m)} disabled={busy}>Remove</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
