/**
 * Small reusable UI pieces: badges, modal, empty state, error box, progress bar.
 * Kept together because each one is only a few lines.
 */
import { useEffect } from "react";
import { createPortal } from "react-dom";

import { ISSUE_STATUS_OPTIONS, PRIORITY_OPTIONS, PROJECT_STATUS_OPTIONS, SEVERITY_OPTIONS, STATUS_OPTIONS, labelFor } from "../utils/format.js";

/** Coloured pill for a task status. */
export function StatusBadge({ status }) {
  return <span className={`badge status-${status}`}>{labelFor(STATUS_OPTIONS, status)}</span>;
}

/** Coloured pill for a task priority. */
export function PriorityBadge({ priority }) {
  return <span className={`badge priority-${priority}`}>{labelFor(PRIORITY_OPTIONS, priority)}</span>;
}

/** Coloured pill for an issue status. */
export function IssueStatusBadge({ status }) {
  return <span className={`badge issue-${status}`}>{labelFor(ISSUE_STATUS_OPTIONS, status)}</span>;
}

/** Coloured pill for an issue's severity. */
export function SeverityBadge({ severity }) {
  return <span className={`badge severity-${severity}`}>{labelFor(SEVERITY_OPTIONS, severity)}</span>;
}

/** Coloured pill for a project status. */
export function ProjectStatusBadge({ status }) {
  return <span className={`badge project-${status}`}>{labelFor(PROJECT_STATUS_OPTIONS, status)}</span>;
}

/** Thin bar showing a percentage, e.g. project progress. */
export function ProgressBar({ percent }) {
  return (
    <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
      <div className="progress-fill" style={{ width: `${percent}%` }} />
    </div>
  );
}

/** A red box for error messages (renders nothing when there is no error). */
export function ErrorBox({ message }) {
  if (!message) return null;
  return <div className="error-box" role="alert">{message}</div>;
}

/** Friendly message shown when a list has nothing in it. */
export function EmptyState({ title, hint, action }) {
  return (
    <div className="empty-state">
      <div className="empty-title">{title}</div>
      {hint && <div className="empty-hint">{hint}</div>}
      {action}
    </div>
  );
}

/** A dialog box over the page. Closes on the ✕ button, the Escape key or a click outside. */
export function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    // Close the dialog when Escape is pressed.
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Rendered straight into <body> (a "portal"), so no parent's blur, transform or
  // sticky header can trap the dialog: it always covers the whole screen.
  return createPortal(
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} onMouseDown={(event) => event.stopPropagation()}>
        <div className="modal-header">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}
