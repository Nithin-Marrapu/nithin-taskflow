/**
 * The 🔔 bell in the top bar.
 *
 * Shows a red badge with the number of unread notifications. Click it to open
 * the list; click a notification to mark it read and open its task.
 * It reloads by itself whenever the server pushes a "notification" event,
 * so new messages appear without refreshing the page.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { notificationsApi, tasksApi } from "../api/index.js";
import { useLiveEvent } from "../live/LiveUpdates.jsx";
import { timeAgo } from "../utils/format.js";
import TaskDetailModal from "./TaskDetailModal.jsx";

// One small icon per kind of notification.
const ICONS = {
  assigned: "📌",
  status_changed: "🔄",
  comment: "💬",
  mention: "@",
  due_soon: "⏰",
  overdue: "⚠️",
};

export default function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState({ items: [], unread_count: 0 });
  const [viewing, setViewing] = useState(null); // task opened from a notification
  const boxRef = useRef(null);

  // Ask the server for the latest notifications (it also adds due-date reminders).
  const load = useCallback(() => {
    notificationsApi.list().then(setData).catch(() => {});
  }, []);

  useEffect(load, [load]); // once when the page opens
  useLiveEvent(["notification"], load); // and every time the server says something new arrived

  // Close the list when clicking anywhere outside it.
  useEffect(() => {
    if (!open) return undefined;
    const closeIfOutside = (event) => boxRef.current && !boxRef.current.contains(event.target) && setOpen(false);
    document.addEventListener("mousedown", closeIfOutside);
    return () => document.removeEventListener("mousedown", closeIfOutside);
  }, [open]);

  // Mark as read, then open the task it is about (if the user can still see it).
  const openNotification = async (notification) => {
    setOpen(false);
    if (!notification.is_read) {
      await notificationsApi.markRead(notification.id).catch(() => {});
      load();
    }
    if (notification.task_id) {
      tasksApi.get(notification.task_id).then(setViewing).catch(() => {}); // task deleted or re-assigned: skip
    }
  };

  const markAllRead = async () => {
    await notificationsApi.markAllRead().catch(() => {});
    load();
  };

  return (
    <div className="bell" ref={boxRef}>
      <button
        className="icon-btn"
        onClick={() => setOpen(!open)}
        aria-label={`Notifications, ${data.unread_count} unread`}
        title="Notifications"
      >
        🔔
        {data.unread_count > 0 && <span className="bell-count">{data.unread_count > 9 ? "9+" : data.unread_count}</span>}
      </button>

      {open && (
        <div className="bell-panel" role="dialog" aria-label="Notifications">
          <div className="bell-header">
            <strong>Notifications</strong>
            {data.unread_count > 0 && <button className="link-btn small" onClick={markAllRead}>Mark all read</button>}
          </div>
          <ul className="bell-list">
            {data.items.map((n) => (
              <li key={n.id}>
                <button className={`bell-item ${n.is_read ? "" : "unread"}`} onClick={() => openNotification(n)}>
                  <span className={`bell-icon kind-${n.kind}`} aria-hidden="true">{ICONS[n.kind] ?? "•"}</span>
                  <span>
                    <span className="bell-message">{n.message}</span>
                    <span className="muted small">{timeAgo(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
            {data.items.length === 0 && <li className="bell-empty muted">You're all caught up 🎉</li>}
          </ul>
        </div>
      )}

      {viewing && <TaskDetailModal task={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
