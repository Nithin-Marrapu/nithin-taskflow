/**
 * "Suggested" people for a task, shown under the Assign to dropdown.
 *
 * While the admin types a title, Kairo asks (after a short pause) who fits best:
 * similar work done before, a matching job title, knowing the project, and how
 * busy they are. Each chip shows the reasons; clicking one picks that person.
 */
import { useEffect, useState } from "react";

import { usersApi } from "../api/index.js";

const WAIT_MS = 450; // pause after typing before asking, so we don't ask on every key

export default function AssigneeSuggestions({ title, projectId, selectedId, onPick }) {
  const [suggestions, setSuggestions] = useState([]);

  useEffect(() => {
    const text = title.trim();
    if (text.length < 3) {
      setSuggestions([]);
      return undefined;
    }
    let cancelled = false; // ignore answers for an older title
    const timer = setTimeout(() => {
      usersApi
        .suggestAssignee(text, projectId || "")
        .then((result) => !cancelled && setSuggestions(result))
        .catch(() => !cancelled && setSuggestions([]));
    }, WAIT_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [title, projectId]);

  if (!suggestions.length) return null;
  return (
    <div className="suggestions" aria-live="polite">
      <span className="suggestions-label">✨ Suggested</span>
      <div className="suggestion-list">
        {suggestions.map((person) => (
          <button
            type="button"
            key={person.user_id}
            className={`suggestion ${String(selectedId) === String(person.user_id) ? "is-picked" : ""}`}
            onClick={() => onPick(person.user_id)}
            title={person.reasons.join(" · ")}
          >
            <span className="suggestion-name">
              {person.full_name}
              {person.best && <span className="best-pill">Best fit</span>}
            </span>
            <span className="suggestion-reasons">{person.reasons.join(" · ")}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
