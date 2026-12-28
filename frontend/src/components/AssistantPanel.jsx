/**
 * Kairo Assistant: the chat panel in the bottom-right corner of every page.
 *
 *   - Click "✨ Ask Kairo" (or press Ctrl+K) to open it.
 *   - Ask in plain English: "What's due this week?", "Summarize Client Portal",
 *     "Mark Upgrade AOS as done", "Create a task to verify backups for Karthik".
 *   - Tasks in the answer are cards you can click to open.
 *   - Suggested changes come as cards with a Confirm button. Nothing changes
 *     until you confirm, and confirming uses the normal API with its normal checks.
 *
 * The conversation lives in this component's state, which stays while you move
 * between pages (the panel is part of the Layout, which doesn't reload).
 */
import { useEffect, useRef, useState } from "react";

import { assistantApi, tasksApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { confetti } from "../utils/effects.js";
import { STATUS_OPTIONS, formatDate, labelFor } from "../utils/format.js";
import TaskDetailModal from "./TaskDetailModal.jsx";
import TaskFormModal from "./TaskFormModal.jsx";
import { PriorityBadge } from "./ui.jsx";

// Starter questions, different for admins and employees.
// `fill: true` puts the text in the box for you to finish instead of sending it.
const SUGGESTIONS = {
  admin: [
    { text: "What's due this week?" },
    { text: "Show overdue tasks" },
    { text: "Who has the least work?" },
    { text: "Create a task to ", fill: true },
  ],
  employee: [
    { text: "What should I work on next?" },
    { text: "What's due this week?" },
    { text: "Show my overdue tasks" },
    { text: "Mark ", fill: true },
  ],
};

/** One task card inside an answer; click to open the task. */
function TaskChip({ task, onOpen }) {
  return (
    <button className={`assistant-task ${task.is_overdue ? "overdue" : ""}`} onClick={() => onOpen(task)}>
      <span className="assistant-task-title">{task.title}</span>
      <span className="assistant-task-meta">
        <PriorityBadge priority={task.priority} />
        <span>{labelFor(STATUS_OPTIONS, task.status)}</span>
        {task.assignee && <span>· {task.assignee.full_name}</span>}
        {task.due_date && <span>· {task.is_overdue ? "overdue " : "due "}{formatDate(task.due_date)}</span>}
      </span>
    </button>
  );
}

/** A suggested change with Confirm / Dismiss buttons. */
function ActionCard({ action, state, onConfirm, onDismiss }) {
  if (state === "done") return <div className="assistant-action done">✅ Done</div>;
  if (state === "dismissed") return <div className="assistant-action dismissed">Dismissed</div>;
  return (
    <div className="assistant-action">
      <span>{action.label}</span>
      <div className="assistant-action-buttons">
        <button className="btn btn-primary btn-small" onClick={onConfirm} disabled={state === "working"}>
          {state === "working" ? "Working…" : "Confirm"}
        </button>
        <button className="btn btn-ghost btn-small" onClick={onDismiss}>Dismiss</button>
      </div>
    </div>
  );
}

export default function AssistantPanel() {
  const { user, isAdmin } = useAuth();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]); // { role, content, tasks?, actions?, source? }
  const [actionStates, setActionStates] = useState({}); // "msgIndex-actionIndex" → working | done | dismissed
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const [viewing, setViewing] = useState(null); // task opened from a card
  const [drafting, setDrafting] = useState(null); // AI draft being reviewed in the task form
  const listRef = useRef(null);
  const inputRef = useRef(null);

  // Ctrl+K (Cmd+K on a Mac) opens and closes the panel.
  useEffect(() => {
    const onKey = (event) => {
      if (event.key.toLowerCase() === "k" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Keep the newest message in view, and focus the input when the panel opens.
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, thinking]);
  useEffect(() => {
    if (open) setTimeout(() => inputRef.current?.focus(), 150);
  }, [open]);

  /** Add a message from the assistant (used for confirmations too). */
  const say = (content, extra = {}) => setMessages((current) => [...current, { role: "assistant", content, ...extra }]);

  // Send the question with the recent conversation, then show the answer.
  const send = async (text) => {
    const question = text.trim();
    if (!question || thinking) return;
    const history = [...messages, { role: "user", content: question }];
    setMessages(history);
    setInput("");
    setThinking(true);
    try {
      const payload = history.slice(-10).map(({ role, content }) => ({ role, content }));
      const answer = await assistantApi.chat(payload);
      say(answer.reply, { tasks: answer.tasks, actions: answer.actions, source: answer.source });
    } catch (err) {
      say(`Sorry, something went wrong: ${err.message}`);
    } finally {
      setThinking(false);
    }
  };

  // A starter chip: send it, or put it in the box to finish typing.
  const pickSuggestion = (suggestion) => {
    if (!suggestion.fill) return send(suggestion.text);
    setInput(suggestion.text);
    inputRef.current?.focus();
    return undefined;
  };

  const setActionState = (key, state) => setActionStates((current) => ({ ...current, [key]: state }));

  // Confirm button: create opens the normal task form; status changes go straight to the API.
  const confirm = async (action, key, button) => {
    if (action.kind === "create_task") {
      setDrafting({ draft: action.draft, key });
      return;
    }
    setActionState(key, "working");
    try {
      const saved = await tasksApi.update(action.task_id, { status: action.status });
      setActionState(key, "done");
      say(`Done: "${saved.title}" is now ${labelFor(STATUS_OPTIONS, saved.status)}.`, { tasks: [saved] });
      if (action.status === "completed" && button) {
        const box = button.getBoundingClientRect();
        confetti(box.left + box.width / 2, box.top); // 🎉
      }
    } catch (err) {
      setActionState(key, undefined);
      say(`I couldn't do that: ${err.message}`);
    }
  };

  const suggestions = SUGGESTIONS[isAdmin ? "admin" : "employee"];
  const lastSource = [...messages].reverse().find((m) => m.source)?.source;

  return (
    <>
      <button
        className={`assistant-fab ${open ? "is-open" : ""}`}
        onClick={() => setOpen(!open)}
        aria-label={open ? "Close Kairo Assistant" : "Open Kairo Assistant"}
        title="Kairo Assistant (Ctrl+K)"
      >
        {open ? "✕" : "✨ Ask Kairo"}
      </button>

      {open && (
        <section className="assistant-panel" role="dialog" aria-label="Kairo Assistant">
          <header className="assistant-header">
            <div>
              <strong>Kairo Assistant</strong>
              <div className="muted small">
                {lastSource === "ollama" ? "Local LLM (Ollama)" : lastSource === "rules" ? "Built-in rules" : "Ask about your tasks"}
              </div>
            </div>
            {messages.length > 0 && (
              <button className="btn btn-ghost btn-small" onClick={() => { setMessages([]); setActionStates({}); }}>
                Clear
              </button>
            )}
          </header>

          <div className="assistant-messages" ref={listRef}>
            {messages.length === 0 && (
              <div className="assistant-welcome">
                <p>Hi {user.full_name.split(" ")[0]} 👋 I know your tasks. Ask me anything, or try:</p>
                <div className="assistant-suggestions">
                  {suggestions.map((s) => (
                    <button key={s.text} className="assistant-chip" onClick={() => pickSuggestion(s)}>
                      {s.fill ? `${s.text.trim()}…` : s.text}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((message, index) => (
              <div key={index} className={`assistant-msg ${message.role}`}>
                <div className="assistant-bubble">{message.content}</div>
                {message.tasks?.length > 0 && (
                  <div className="assistant-tasks">
                    {message.tasks.map((task) => <TaskChip key={task.id} task={task} onOpen={setViewing} />)}
                  </div>
                )}
                {message.actions?.map((action, actionIndex) => {
                  const key = `${index}-${actionIndex}`;
                  return (
                    <ActionCard
                      key={key}
                      action={action}
                      state={actionStates[key]}
                      onConfirm={(event) => confirm(action, key, event?.currentTarget)}
                      onDismiss={() => setActionState(key, "dismissed")}
                    />
                  );
                })}
              </div>
            ))}

            {thinking && (
              <div className="assistant-msg assistant">
                <div className="assistant-bubble ai-thinking" aria-label="Thinking"><span /><span /><span /></div>
              </div>
            )}
          </div>

          <form className="assistant-input" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <input
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about your tasks…"
              maxLength={2000}
              aria-label="Message Kairo Assistant"
            />
            <button className="btn btn-primary btn-small" disabled={thinking || !input.trim()}>Send</button>
          </form>
        </section>
      )}

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
      {drafting && (
        <TaskFormModal
          projectId={null}
          draft={drafting.draft}
          onClose={() => setDrafting(null)}
          onSaved={(saved) => {
            setActionState(drafting.key, "done");
            setDrafting(null);
            say(`Created "${saved.title}"${saved.assignee ? ` and assigned it to ${saved.assignee.full_name}` : ""}.`, {
              tasks: [saved],
            });
          }}
        />
      )}
    </>
  );
}
