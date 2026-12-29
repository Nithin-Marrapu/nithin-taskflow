/** Small display helpers shared across pages. */

export const STATUS_OPTIONS = [
  { value: "todo", label: "To Do" },
  { value: "in_progress", label: "In Progress" },
  { value: "review", label: "Review" },
  { value: "completed", label: "Completed" },
];

export const PRIORITY_OPTIONS = [
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

export const PROJECT_STATUS_OPTIONS = [
  { value: "active", label: "Active" },
  { value: "on_hold", label: "On Hold" },
  { value: "completed", label: "Completed" },
];

/** Find the readable label for a value, e.g. "in_progress" → "In Progress". */
export function labelFor(options, value) {
  return options.find((option) => option.value === value)?.label ?? value;
}

/** "2026-12-31" → "31 Dec 2026". Empty dates show as a dash. */
export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return date.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

/** Date and time, for the activity history. */
export function formatDateTime(value) {
  if (!value) return "—";
  // The API sends UTC; add "Z" if missing so the browser converts it to local time.
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
  return date.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** First letters of a name, for avatar circles: "Ravi Kumar" → "RK". */
export function initials(name = "") {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

/** "just now", "5 min ago", "3 h ago", "2 days ago" — for notifications and comments. */
export function timeAgo(value) {
  if (!value) return "";
  // The API sends UTC times; older rows may lack the "Z", so add it to read them as UTC.
  const text = /[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`;
  const seconds = Math.max(0, (Date.now() - new Date(text).getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  const days = Math.floor(seconds / 86400);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

// ----- Issues -----
export const ISSUE_STATUS_OPTIONS = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
];

export const SEVERITY_OPTIONS = [
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

/** The button text for moving an issue to a status, given where it is now. */
export function issueActionLabel(from, to) {
  if (to === "open") return from === "in_progress" ? "Back to open" : "Reopen";
  return { in_progress: "Start work", resolved: "Mark resolved", closed: "Close" }[to];
}
