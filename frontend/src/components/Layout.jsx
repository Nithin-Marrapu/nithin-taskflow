/**
 * The frame around every page: sidebar navigation + top bar.
 *
 * Each panel has its own links and its own colour, so it's always obvious
 * which panel you're in:
 *   Admin panel              → Dashboard, Projects, All Tasks, Employees, Leaderboard
 *   Employee panel           → Dashboard, My Board, My Projects, My Tasks, Leaderboard
 */
import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../context/AuthContext.jsx";
import { initials } from "../utils/format.js";

const ADMIN_LINKS = [
  { path: "dashboard", label: "Dashboard", icon: "▦" },
  { path: "projects", label: "Projects", icon: "▤" },
  { path: "tasks", label: "All Tasks", icon: "✓" },
  { path: "employees", label: "Employees", icon: "☺" },
  { path: "leaderboard", label: "Leaderboard", icon: "🏆" },
];

const EMPLOYEE_LINKS = [
  { path: "dashboard", label: "My Dashboard", icon: "▦" },
  { path: "board", label: "My Board", icon: "▥" },
  { path: "projects", label: "My Projects", icon: "▤" },
  { path: "tasks", label: "My Tasks", icon: "✓" },
  { path: "leaderboard", label: "Leaderboard", icon: "🏆" },
];

// Sidebar + top bar; the current page is drawn where <Outlet /> is.
export default function Layout() {
  const { user, isAdmin, panelPath, logout } = useAuth();
  const links = isAdmin ? ADMIN_LINKS : EMPLOYEE_LINKS;

  return (
    <div className={`app-shell ${isAdmin ? "theme-admin" : "theme-employee"}`}>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">✓</span>
          <span>TaskFlow</span>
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
          <Outlet />
        </main>
      </div>
    </div>
  );
}
