/**
 * The frame around every page: sidebar navigation + top bar.
 * The sidebar links change with the role: admins get "Employees", and
 * employees see "My Tasks" instead of "All Tasks".
 */
import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../context/AuthContext.jsx";
import { initials } from "../utils/format.js";

// Sidebar + top bar; the current page is drawn where <Outlet /> is.
export default function Layout() {
  const { user, isAdmin, logout } = useAuth();

  const links = [
    { to: "/dashboard", label: "Dashboard", icon: "▦" },
    { to: "/projects", label: isAdmin ? "Projects" : "My Projects", icon: "▤" },
    { to: "/tasks", label: isAdmin ? "All Tasks" : "My Tasks", icon: "✓" },
    ...(isAdmin ? [{ to: "/employees", label: "Employees", icon: "☺" }] : []),
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">✓</span>
          <span>TaskFlow</span>
        </div>
        <div className="panel-tag">{isAdmin ? "Admin panel" : "Employee panel"}</div>
        <nav>
          {links.map((link) => (
            <NavLink key={link.to} to={link.to} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <span className="nav-icon" aria-hidden="true">{link.icon}</span>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="main">
        <header className="topbar">
          <div />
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
