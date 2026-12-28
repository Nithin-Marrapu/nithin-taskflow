/**
 * Nutanix Ops (admin): Nutanix Prism Central alerts and the tasks Kairo created for them.
 *
 *   - Demo mode (no PRISM_URL in .env): sample alerts, plus "Simulate alert" to raise a
 *     new one live during a demo and watch it land on someone's board.
 *   - Live mode: alerts are pulled from Prism Central every few minutes, or on "Sync now".
 *
 * Each alert links to its task; the page reloads live when tasks change.
 * Also shows the cluster health card and the Microsoft Teams connection.
 */
import { useCallback, useEffect, useState } from "react";

import { infraApi, tasksApi } from "../api/index.js";
import ClusterHealthCard from "../components/ClusterHealthCard.jsx";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import TeamsCard from "../components/TeamsCard.jsx";
import { EmptyState, ErrorBox } from "../components/ui.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { confetti } from "../utils/effects.js";
import { timeAgo } from "../utils/format.js";

const SEVERITY_ICON = { critical: "🔴", warning: "🟠", info: "🔵" };

/** One number box at the top of the page. */
function Stat({ label, value, tone = "" }) {
  return (
    <div className={`stat-card ${tone}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

export default function NutanixOpsPage() {
  const [status, setStatus] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState(""); // result of the last button press
  const [busy, setBusy] = useState(""); // which button is working: "sync" | "simulate" | ""
  const [viewing, setViewing] = useState(null); // task opened from an alert

  // Load the connection status and the alert list together.
  const load = useCallback(() => {
    Promise.all([infraApi.status(), infraApi.alerts()])
      .then(([newStatus, newAlerts]) => {
        setStatus(newStatus);
        setAlerts(newAlerts);
        setError("");
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(load, [load]);
  useLiveEvent(["task_changed", "comment"], load);

  // "Sync now": pull alerts from Prism Central (or the demo data).
  const syncNow = async () => {
    setBusy("sync");
    try {
      const result = await infraApi.sync();
      setMessage(result.error ? `Sync problem: ${result.error}` : `Synced: ${result.created} new, ${result.resolved} resolved.`);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  };

  // "Simulate alert" (demo): raise a realistic alert, as if Prism just reported it.
  const simulate = async (event) => {
    setBusy("simulate");
    const button = event.currentTarget;
    try {
      const alert = await infraApi.simulateAlert();
      setMessage(`New ${alert.severity} alert "${alert.title}" → task assigned to ${alert.assignee_name ?? "nobody"}.`);
      const box = button.getBoundingClientRect();
      confetti(box.left + box.width / 2, box.top, 40);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  };

  const resolve = async (alert) => {
    await infraApi.resolve(alert.id).catch((err) => setError(err.message));
    load();
  };

  const openTask = (taskId) => tasksApi.get(taskId).then(setViewing).catch((err) => setError(err.message));

  if (!status && !error) return <div className="page-loading">Connecting to Prism Central…</div>;
  const demo = status?.mode === "demo";

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Nutanix Ops</h1>
          <p className="muted">
            Nutanix Prism Central alerts become assigned tasks automatically.{" "}
            <span className={`mode-pill ${demo ? "demo" : "live"}`}>
              {demo ? "Demo mode: sample data" : `Live: ${status?.prism_url}`}
            </span>
          </p>
        </div>
        <div className="header-actions">
          {demo && (
            <button className="btn btn-primary" onClick={simulate} disabled={busy !== ""}>
              {busy === "simulate" ? "Raising…" : "⚡ Simulate alert"}
            </button>
          )}
          <button className="btn" onClick={syncNow} disabled={busy !== ""}>
            {busy === "sync" ? "Syncing…" : "↻ Sync now"}
          </button>
        </div>
      </div>

      <ErrorBox message={error || (status?.last_error ? `Last sync failed: ${status.last_error}` : "")} />
      {message && <div className="info-box">{message}</div>}

      {status && (
        <div className="stat-grid stagger">
          <Stat label="Open alerts" value={status.open_alerts} tone={status.open_alerts ? "tone-red" : "tone-green"} />
          <Stat label="Resolved" value={status.resolved_alerts} tone="tone-green" />
          <Stat label="Critical open" value={alerts.filter((a) => a.state === "open" && a.severity === "critical").length} tone="tone-amber" />
          <Stat label="Last sync" value={status.last_sync ? timeAgo(status.last_sync) : "never"} />
        </div>
      )}

      <ClusterHealthCard showLink={false} />

      <section className="card">
        <div className="card-header"><h2>Alerts</h2></div>
        {alerts.length === 0 ? (
          <EmptyState title="No alerts yet" hint={demo ? "Click Sync now to load sample alerts, or Simulate alert." : "Click Sync now to pull alerts from Prism Central."} />
        ) : (
          <div className="table-wrap">
            <table className="table stagger-rows">
              <thead>
                <tr><th>Severity</th><th>Alert</th><th>Affected</th><th>Assigned to</th><th>Seen</th><th>State</th><th aria-label="Actions" /></tr>
              </thead>
              <tbody>
                {alerts.map((alert) => (
                  <tr key={alert.id} className={alert.state === "resolved" ? "row-inactive" : ""}>
                    <td><span className={`badge severity-${alert.severity}`}>{SEVERITY_ICON[alert.severity]} {alert.severity}</span></td>
                    <td>
                      {alert.task_id
                        ? <button className="link-btn" onClick={() => openTask(alert.task_id)}>{alert.title}</button>
                        : alert.title}
                    </td>
                    <td className="muted">{alert.entity ?? "—"}</td>
                    <td>{alert.assignee_name ?? <span className="muted">Unassigned</span>}</td>
                    <td className="muted">{timeAgo(alert.first_seen)}</td>
                    <td>{alert.state === "open" ? <span className="badge overdue">Open</span> : <span className="badge status-completed">Resolved</span>}</td>
                    <td className="row-actions">
                      {alert.state === "open" && <button className="btn btn-small" onClick={() => resolve(alert)}>Resolve</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {demo && (
        <section className="card">
          <h2>Connect your real Prism Central</h2>
          <p className="muted">Add these lines to the backend's <code>.env</code> and restart. Alerts then sync every 2 minutes.</p>
          <pre className="code-block">{`PRISM_URL=https://172.16.0.252:9440
PRISM_USERNAME=<service account>
PRISM_PASSWORD=<password>
PRISM_VERIFY_SSL=false`}</pre>
        </section>
      )}

      <TeamsCard />

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
