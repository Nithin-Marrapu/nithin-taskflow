/**
 * Microsoft Teams connection (Nutanix Ops page).
 *
 * On: Nutanix alerts (warning and worse by default) are posted to the channel,
 * and admins can send the morning brief there. "Send test message" checks it works.
 * Off: shows the one .env line needed to switch it on.
 */
import { useEffect, useState } from "react";

import { teamsApi } from "../api/index.js";
import { timeAgo } from "../utils/format.js";
import { ErrorBox } from "./ui.jsx";

export default function TeamsCard() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    teamsApi.status().then(setStatus).catch((err) => setError(err.message));
  }, []);

  const sendTest = async () => {
    setSending(true);
    setError("");
    try {
      setStatus(await teamsApi.test());
      setSent(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  if (!status) return null;
  return (
    <section className="card">
      <div className="card-header">
        <h2>💬 Microsoft Teams</h2>
        <span className={`mode-pill ${status.enabled ? "live" : "demo"}`}>{status.enabled ? "Connected" : "Off"}</span>
      </div>
      <ErrorBox message={error || (status.last_error ? `Last message failed: ${status.last_error}` : "")} />
      {status.enabled ? (
        <>
          <p className="muted">
            New Nutanix alerts are posted to your channel with who they were assigned to, and the morning brief
            can be sent there from the dashboard.
            {status.last_sent && ` Last message ${timeAgo(status.last_sent)}.`}
          </p>
          {sent && <div className="info-box">✅ Test message sent. Check the channel.</div>}
          <button className="btn" onClick={sendTest} disabled={sending}>{sending ? "Sending…" : "Send test message"}</button>
        </>
      ) : (
        <>
          <p className="muted">
            Post Nutanix alerts and the morning brief to a Teams channel. In Teams, add a <b>Workflows</b> webhook
            (“Post to a channel when a webhook request is received”) or an Incoming Webhook to the channel, copy
            its URL, add it to the backend’s <code>.env</code> and restart:
          </p>
          <pre className="code-block">{`TEAMS_WEBHOOK_URL=<the webhook URL>
TEAMS_MIN_SEVERITY=warning      # critical | warning | info
PUBLIC_URL=http://172.16.8.33   # for "Open in Kairo" buttons`}</pre>
        </>
      )}
    </section>
  );
}
