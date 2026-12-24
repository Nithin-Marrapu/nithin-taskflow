/** Read-only view of one task with its full change history. */
import { useEffect, useState } from "react";

import { tasksApi } from "../api/index.js";
import { formatDate, formatDateTime } from "../utils/format.js";
import { Modal, PriorityBadge, StatusBadge } from "./ui.jsx";

// Shows the task's details and loads its history when opened.
export default function TaskDetailModal({ task, onClose }) {
  const [activity, setActivity] = useState([]);

  useEffect(() => {
    tasksApi.activity(task.id).then(setActivity).catch(() => setActivity([]));
  }, [task.id]);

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
