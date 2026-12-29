/**
 * Activity (admin): the audit log, "who did what, and when", for the whole company.
 *
 * Every login (and failed login), person, project, task, comment and Nutanix event
 * is one line. Filter by area (chips with counts), person, words and dates.
 * Lines are grouped by day, newest first; a line about a task opens it.
 * New events appear live when tasks or comments change.
 */
import { useCallback, useEffect, useState } from "react";

import { auditApi, tasksApi, usersApi } from "../api/index.js";
import TaskDetailModal from "../components/TaskDetailModal.jsx";
import { EmptyState, ErrorBox } from "../components/ui.jsx";
import { useLiveEvent } from "../live/LiveUpdates.jsx";

const PAGE_SIZE = 50;

// The areas of the log, in the order the chips show them.
const CATEGORIES = [
  { key: "", label: "All", icon: "🕑" },
  { key: "task", label: "Tasks", icon: "✓" },
  { key: "comment", label: "Comments", icon: "💬" },
  { key: "issue", label: "Issues", icon: "🐞" },
  { key: "attachment", label: "Files", icon: "📎" },
  { key: "nutanix", label: "Nutanix", icon: "🖥️" },
  { key: "project", label: "Projects", icon: "▤" },
  { key: "user", label: "People", icon: "☺" },
  { key: "auth", label: "Logins", icon: "🔑" },
];
const ICON = Object.fromEntries(CATEGORIES.map((c) => [c.key, c.icon]));
// Events that deserve a warning colour.
const WARN_ACTIONS = new Set(["auth.login_failed", "auth.login_blocked", "user.deactivated", "task.deleted", "project.deleted"]);

const EMPTY_FILTERS = { category: "", actor_id: "", search: "", date_from: "", date_to: "" };

/** "Today", "Yesterday" or "Mon 21 Dec". */
function dayLabel(iso) {
  const day = new Date(iso);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (day.toDateString() === today.toDateString()) return "Today";
  if (day.toDateString() === yesterday.toDateString()) return "Yesterday";
  return day.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

/** Events → [{label, events}] by calendar day, keeping the newest-first order. */
function groupByDay(events) {
  const groups = [];
  events.forEach((event) => {
    const label = dayLabel(event.created_at);
    if (!groups.length || groups[groups.length - 1].label !== label) groups.push({ label, events: [] });
    groups[groups.length - 1].events.push(event);
  });
  return groups;
}

export default function ActivityPage() {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [events, setEvents] = useState([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState({});
  const [people, setPeople] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [viewing, setViewing] = useState(null);

  // Everyone, for the "Person" filter (including admins and deactivated people).
  useEffect(() => {
    usersApi.list().then(setPeople).catch(() => setPeople([]));
  }, []);

  // First page for the current filters (also used for live refresh).
  const load = useCallback(() => {
    auditApi
      .list({ ...filters, limit: PAGE_SIZE, offset: 0 })
      .then((page) => {
        setEvents(page.items);
        setTotal(page.total);
        setCounts(page.categories);
        setError("");
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [filters]);

  useEffect(load, [load]);
  useLiveEvent(["task_changed", "comment"], load);

  // "Load more": the next page, added below.
  const loadMore = () => {
    auditApi
      .list({ ...filters, limit: PAGE_SIZE, offset: events.length })
      .then((page) => setEvents((current) => [...current, ...page.items]))
      .catch((err) => setError(err.message));
  };

  const setFilter = (key) => (event) => setFilters((current) => ({ ...current, [key]: event.target.value }));
  const allCount = Object.values(counts).reduce((sum, n) => sum + n, 0);

  const openTask = async (taskId) => {
    try {
      setViewing(await tasksApi.get(taskId));
    } catch {
      setError("That task no longer exists.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Activity</h1>
          <p className="muted">Everything that happens in Kairo: who did what, and when.</p>
        </div>
      </div>

      <div className="chip-row stagger">
        {CATEGORIES.map((category) => (
          <button
            key={category.key || "all"}
            className={`filter-chip ${filters.category === category.key ? "is-active" : ""}`}
            onClick={() => setFilters((current) => ({ ...current, category: category.key }))}
          >
            <span aria-hidden="true">{category.icon}</span> {category.label}
            <span className="chip-count">{category.key ? counts[category.key] ?? 0 : allCount}</span>
          </button>
        ))}
      </div>

      <section className="card">
        <div className="toolbar">
          <input className="search" placeholder="Search the log…" value={filters.search} onChange={setFilter("search")} />
          <select value={filters.actor_id} onChange={setFilter("actor_id")} aria-label="Person">
            <option value="">Everyone</option>
            {people.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}
          </select>
          <label className="date-filter">
            From
            <input type="date" value={filters.date_from} max={filters.date_to || undefined} onChange={setFilter("date_from")} />
          </label>
          <label className="date-filter">
            to
            <input type="date" value={filters.date_to} min={filters.date_from || undefined} onChange={setFilter("date_to")} />
          </label>
          {JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS) && (
            <button className="btn btn-ghost" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>
          )}
        </div>

        <ErrorBox message={error} />
        {!loading && events.length === 0 ? (
          <EmptyState title="Nothing here yet" hint="Events appear as people log in and work on tasks." />
        ) : (
          <div className="timeline">
            {groupByDay(events).map((group) => (
              <div key={group.label} className="timeline-day">
                <div className="timeline-day-label">{group.label}</div>
                {group.events.map((event) => (
                  <div key={event.id} className={`timeline-row ${WARN_ACTIONS.has(event.action) ? "is-warning" : ""}`}>
                    <span className={`timeline-icon cat-${event.category}`} aria-hidden="true">{ICON[event.category] ?? "•"}</span>
                    <div className="timeline-body">
                      {event.target_type === "task" && event.target_id ? (
                        <button className="link-btn timeline-summary" onClick={() => openTask(event.target_id)}>{event.summary}</button>
                      ) : (
                        <span className="timeline-summary">{event.summary}</span>
                      )}
                      <span className="muted small">
                        {event.actor_name} · {new Date(event.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · {event.action}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
        {events.length < total && (
          <div className="pager">
            <span className="muted small">Showing {events.length} of {total}</span>
            <button className="btn btn-small" onClick={loadMore}>Load more</button>
          </div>
        )}
      </section>

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
