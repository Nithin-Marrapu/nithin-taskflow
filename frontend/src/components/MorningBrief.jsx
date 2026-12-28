/**
 * ☀️ Morning brief: today's standup summary in one click.
 *
 * Admins get the team view (Nutanix alerts, overdue, due today, done yesterday,
 * team load, projects at risk); employees get their own day.
 * Copy puts it on the clipboard as plain text; admins can also post it to Teams.
 * A line about a task opens that task.
 */
import { useEffect, useState } from "react";

import { briefApi, tasksApi, teamsApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import TaskDetailModal from "./TaskDetailModal.jsx";
import { ErrorBox, Modal } from "./ui.jsx";

/** The button that opens the brief. */
export function MorningBriefButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="btn btn-primary no-print" onClick={() => setOpen(true)}>☀️ Morning brief</button>
      {open && <MorningBriefModal onClose={() => setOpen(false)} />}
    </>
  );
}

function MorningBriefModal({ onClose }) {
  const { isAdmin } = useAuth();
  const [brief, setBrief] = useState(null);
  const [teamsOn, setTeamsOn] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState(""); // "Copied" / "Sent to Teams"
  const [sending, setSending] = useState(false);
  const [viewing, setViewing] = useState(null);

  useEffect(() => {
    briefApi.get().then(setBrief).catch((err) => setError(err.message));
    if (isAdmin) teamsApi.status().then((s) => setTeamsOn(s.enabled)).catch(() => setTeamsOn(false));
  }, [isAdmin]);

  // Copy the plain-text version (works for Teams, Slack, email).
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(brief.text);
      setNote("Copied to the clipboard.");
    } catch {
      setNote("Couldn't copy: select the text and copy it by hand.");
    }
  };

  const sendToTeams = async () => {
    setSending(true);
    try {
      const result = await briefApi.sendToTeams();
      setNote(result.message);
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const openTask = async (taskId) => {
    try {
      setViewing(await tasksApi.get(taskId));
    } catch {
      setError("That task no longer exists.");
    }
  };

  return (
    <Modal title="☀️ Morning brief" onClose={onClose} wide>
      <ErrorBox message={error} />
      {!brief && !error && <p className="muted">Putting today together…</p>}
      {brief && (
        <div className="brief">
          <p className="brief-date muted small">
            {new Date(brief.generated_at).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}
            {" · "}{brief.scope === "team" ? "Team view" : "Your day"}
            {brief.source === "ollama" && " · written with the local LLM"}
          </p>
          <h2 className="brief-greeting">{brief.greeting}</h2>
          <p className="brief-headline">{brief.headline}</p>
          {brief.sections.length === 0 && <p className="muted">Nothing needs attention today.</p>}
          <div className="brief-sections stagger">
            {brief.sections.map((section) => (
              <section key={section.title} className="brief-section">
                <h3><span aria-hidden="true">{section.icon}</span> {section.title}</h3>
                <ul>
                  {section.items.map((item, index) => (
                    <li key={index}>
                      {item.task_id
                        ? <button className="link-btn" onClick={() => openTask(item.task_id)}>{item.text}</button>
                        : item.text}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
          {note && <div className="info-box">{note}</div>}
          <div className="form-actions">
            <button className="btn" onClick={copy}>📋 Copy</button>
            {isAdmin && (
              <button
                className="btn btn-primary"
                onClick={sendToTeams}
                disabled={!teamsOn || sending}
                title={teamsOn ? "Post this brief to the Teams channel" : "Add TEAMS_WEBHOOK_URL to .env to switch Teams on"}
              >
                {sending ? "Sending…" : "Send to Teams"}
              </button>
            )}
          </div>
        </div>
      )}
      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </Modal>
  );
}
