/**
 * "✨ Quick add with AI": type a task in plain English, get a filled-in form.
 *
 * Example: "Fix login bug, high priority, Ravi, due Friday"
 * The backend reads the sentence (see app/services/ai_service.py) and returns a
 * draft. Nothing is saved until the admin checks the form and clicks Save.
 */
import { useState } from "react";

import { aiApi } from "../api/index.js";

const EXAMPLE = "Fix login bug, high priority, Ravi, due Friday";

export default function AiQuickAdd({ projectId = null, onDraft }) {
  const [text, setText] = useState("");
  const [thinking, setThinking] = useState(false);
  const [error, setError] = useState("");

  // Send the sentence to the AI helper and hand the draft to the parent (which opens the form).
  const submit = async (event) => {
    event.preventDefault();
    if (text.trim().length < 3) return;
    setThinking(true);
    setError("");
    try {
      onDraft(await aiApi.draftTask(text.trim(), projectId));
      setText("");
    } catch (err) {
      setError(err.message);
    } finally {
      setThinking(false);
    }
  };

  return (
    <form className={`ai-quick-add ${thinking ? "is-thinking" : ""}`} onSubmit={submit}>
      <span className="ai-spark" aria-hidden="true">✨</span>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={`Quick add with AI, e.g. "${EXAMPLE}"`}
        maxLength={500}
        aria-label="Describe a task in plain English"
      />
      <button className={`btn btn-primary btn-small ${thinking ? "shimmer" : ""}`} disabled={thinking || text.trim().length < 3}>
        {thinking ? "Thinking…" : "Create draft"}
      </button>
      {error && <span className="text-red small">{error}</span>}
    </form>
  );
}
