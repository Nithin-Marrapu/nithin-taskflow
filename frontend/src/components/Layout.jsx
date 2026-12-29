/**
 * The frame around every page: sidebar navigation + top bar.
 *
 * Each panel has its own links and its own colour, so it's always obvious
 * which panel you're in:
 *   Admin panel     → Dashboard, Projects, All Tasks, Calendar, Employees, Leaderboard
 *   Employee panel  → Dashboard, My Board, My Projects, My Tasks, Calendar, Leaderboard
 *
 * The top bar has the live-connection dot, the ✨ effects switch, the 🎄 festive
 * switch, the dark-mode switch and the 🔔 bell. "✨ Ask Kairo" (bottom-right) opens the assistant. Each page fades in out of a blur when you navigate,
 * and in festive mode gentle snow falls in the background (only while effects are on).
 */
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../context/AuthContext.jsx";
import { useLiveStatus } from "../live/LiveUpdates.jsx";
import { effectsEnabled, setEffectsEnabled } from "../utils/effects.js";
import { initials } from "../utils/format.js";
import { applyFestive, applyTheme, festiveEnabled, savedTheme } from "../utils/theme.js";
import AssistantPanel from "./AssistantPanel.jsx";
import ErrorBoundary from "./ErrorBoundary.jsx";
import NotificationBell from "./NotificationBell.jsx";

const ADMIN_LINKS = [
  { path: "dashboard", label: "Dashboard", icon: "▦" },
  { path: "projects", label: "Projects", icon: "▤" },
  { path: "tasks", label: "All Tasks", icon: "✓" },
  { path: "board", label: "Board", icon: "▥" },
  { path: "issues", label: "Issues", icon: "🐞" },
  { path: "calendar", label: "Calendar", icon: "📅" },
  { path: "employees", label: "Employees", icon: "☺" },
  { path: "nutanix", label: "Nutanix Ops", icon: "🖥️" },
  { path: "activity", label: "Activity", icon: "🕑" },
  { path: "leaderboard", label: "Leaderboard", icon: "🏆" },
];

const EMPLOYEE_LINKS = [
  { path: "dashboard", label: "My Dashboard", icon: "▦" },
  { path: "board", label: "My Board", icon: "▥" },
  { path: "issues", label: "Issues", icon: "🐞" },
  { path: "projects", label: "My Projects", icon: "▤" },
  { path: "tasks", label: "My Tasks", icon: "✓" },
  { path: "calendar", label: "Calendar", icon: "📅" },
  { path: "leaderboard", label: "Leaderboard", icon: "🏆" },
];

// Small green/grey dot: green while live updates are connected.
function LiveDot() {
  const live = useLiveStatus();
  return (
    <span className={`live-dot ${live ? "on" : ""}`} title={live ? "Live updates on" : "Reconnecting…"}>
      {live ? "Live" : "Offline"}
    </span>
  );
}

// Sun/moon button that switches light and dark mode.
function ThemeToggle() {
  const [theme, setTheme] = useState(savedTheme());
  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };
  return (
    <button className="icon-btn" onClick={toggle} title="Switch light / dark mode" aria-label="Switch light or dark mode">
      {theme === "dark" ? "☀️" : "🌙"}
    </button>
  );
}

// 🎄 button that switches the optional Christmas look on or off (saved per browser).
function FestiveToggle() {
  const [on, setOn] = useState(festiveEnabled());
  const toggle = () => {
    applyFestive(!on);
    setOn(!on);
  };
  return (
    <button
      className={`icon-btn festive-toggle ${on ? "is-on" : ""}`}
      onClick={toggle}
      title={on ? "Turn the festive look off" : "Turn the festive look on"}
      aria-label={on ? "Turn the festive look off" : "Turn the festive look on"}
      aria-pressed={on}
    >
      🎄
    </button>
  );
}

// ✨ button that switches all animations on or off (saved per browser).
function EffectsToggle() {
  const [on, setOn] = useState(effectsEnabled());
  const toggle = () => {
    setEffectsEnabled(!on);
    setOn(!on);
  };
  return (
    <button
      className={`icon-btn fx-toggle ${on ? "is-on" : ""}`}
      onClick={toggle}
      title={on ? "Turn animations off" : "Turn animations on"}
      aria-label={on ? "Turn animations off" : "Turn animations on"}
      aria-pressed={on}
    >
      ✨
    </button>
  );
}

// Sidebar + top bar; the current page is drawn where <Outlet /> is.
export default function Layout() {
  const { user, isAdmin, panelPath, logout } = useAuth();
  const links = isAdmin ? ADMIN_LINKS : EMPLOYEE_LINKS;
  const location = useLocation(); // a new key per page replays the entrance animation

  // Put the panel colours on <body> too, so dialogs (rendered at body level) match the panel.
  useEffect(() => {
    document.body.classList.toggle("theme-admin", isAdmin);
    document.body.classList.toggle("theme-employee", !isAdmin);
    return () => document.body.classList.remove("theme-admin", "theme-employee");
  }, [isAdmin]);

  return (
    <div className={`app-shell ${isAdmin ? "theme-admin" : "theme-employee"}`}>
      <div className="snow-layer" aria-hidden="true" />
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">K</span>
          <span>Kairo</span>
        </div>
        <div className="panel-tag">{isAdmin ? "Admin panel" : "Employee panel"}</div>
        <nav>
          {links.map((link) => (
            <NavLink
              key={link.path}
              to={`${panelPath}/${link.path}`}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <span className="nav-icon" aria-hidden="true">{link.icon}</span>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="main">
        <header className="topbar">
          <span className={`role-pill ${isAdmin ? "role-pill-admin" : "role-pill-employee"}`}>
            {isAdmin ? "Administrator" : "Employee"}
          </span>
          <div className="topbar-tools">
            <LiveDot />
            <EffectsToggle />
            <FestiveToggle />
            <ThemeToggle />
            <NotificationBell />
          </div>
          <div className="user-chip">
            <span className="avatar">{initials(user.full_name)}</span>
            <div>
              <div className="user-name">{user.full_name}</div>
              <div className="user-role">{user.job_title || user.role}</div>
            </div>
            <button className="btn btn-ghost" onClick={logout}>Log out</button>
          </div>
        </header>
        <main className="content">
          <div key={location.pathname} className="page-enter">
            <Outlet />
          </div>
        </main>
        {/* If the assistant ever crashes, only the assistant disappears, not the page. */}
        <ErrorBoundary>
          <AssistantPanel />
        </ErrorBoundary>
      </div>
    </div>
  );
}
