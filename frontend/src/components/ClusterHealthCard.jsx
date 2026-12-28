/**
 * Cluster health card (admin dashboard and Nutanix Ops).
 *
 * Each cluster from Prism Central with its AOS version, number of nodes and open
 * alerts (red = a critical alert, orange = other alerts, green = none), plus VM
 * totals. Prism is asked at most once a minute. If part of it can't be read,
 * the rest still shows with a short note, so the dashboard never breaks.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { infraApi } from "../api/index.js";
import { useLiveEvent } from "../live/LiveUpdates.jsx";

const STATUS_LABEL = { healthy: "Healthy", warning: "Warnings", critical: "Critical" };

export default function ClusterHealthCard({ showLink = true }) {
  const [health, setHealth] = useState(null);
  const [failed, setFailed] = useState("");

  const load = useCallback(() => {
    infraApi
      .health()
      .then((result) => {
        setHealth(result);
        setFailed("");
      })
      .catch((err) => setFailed(err.message));
  }, []);

  useEffect(load, [load]);
  useLiveEvent(["task_changed"], load); // alert counts change when alert tasks are made or closed

  if (failed) return null; // e.g. an employee: the card simply isn't shown
  if (!health) return <section className="card cluster-card"><p className="muted">Checking clusters…</p></section>;

  return (
    <section className="card cluster-card">
      <div className="card-header">
        <h2>🖥️ Cluster health</h2>
        <span className={`mode-pill ${health.mode}`}>{health.mode === "demo" ? "Demo data" : "Live from Prism"}</span>
      </div>

      <div className="cluster-totals">
        <div><strong>{health.clusters.length}</strong><span className="muted small">clusters</span></div>
        <div><strong>{health.vms_total ?? "—"}</strong><span className="muted small">VMs</span></div>
        <div><strong>{health.vms_on ?? "—"}</strong><span className="muted small">powered on</span></div>
        <div className={health.critical_alerts ? "text-red" : ""}>
          <strong>{health.open_alerts}</strong><span className="muted small">open alerts ({health.critical_alerts} critical)</span>
        </div>
      </div>

      <div className="cluster-grid stagger">
        {health.clusters.map((cluster) => (
          <div key={cluster.name} className={`cluster-tile status-${cluster.status}`}>
            <div className="cluster-name">
              <span className="health-dot" aria-hidden="true" />
              {cluster.name}
            </div>
            <div className="muted small">
              {cluster.version ? `AOS ${cluster.version}` : "AOS —"} · {cluster.nodes ?? "?"} nodes
            </div>
            <div className="cluster-status small">
              {STATUS_LABEL[cluster.status]}
              {cluster.open_alerts > 0 && ` · ${cluster.open_alerts} open alert${cluster.open_alerts === 1 ? "" : "s"}`}
            </div>
          </div>
        ))}
        {health.clusters.length === 0 && <p className="muted small">No clusters could be read yet.</p>}
      </div>

      {health.error && <p className="muted small cluster-note">Some numbers are missing: {health.error}</p>}
      {showLink && <Link className="link-btn small" to="/admin/nutanix">Open Nutanix Ops →</Link>}
    </section>
  );
}
