/**
 * Page routing: two completely separate panels.
 *
 *   /login                     everyone
 *   /admin/...                 admins only    (dashboard, projects, tasks, employees, leaderboard)
 *   /employee/...              employees only (dashboard, board, my projects, my tasks, leaderboard)
 *
 * If an employee types an /admin URL (or an admin types an /employee URL),
 * they see an "Access denied" page instead. This is only the visible layer:
 * the backend also checks the role inside the JWT on every request, so the
 * data is protected even if someone bypasses the frontend.
 */
import { Link, Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import ActivityPage from "./pages/ActivityPage.jsx";
import BoardPage from "./pages/BoardPage.jsx";
import IssuesPage from "./pages/IssuesPage.jsx";
import CalendarPage from "./pages/CalendarPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import EmployeesPage from "./pages/EmployeesPage.jsx";
import NutanixOpsPage from "./pages/NutanixOpsPage.jsx";
import LeaderboardPage from "./pages/LeaderboardPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ProjectDetailPage from "./pages/ProjectDetailPage.jsx";
import ProjectsPage from "./pages/ProjectsPage.jsx";
import TasksPage from "./pages/TasksPage.jsx";

// Shown when someone opens the other role's panel.
function AccessDenied() {
  const { user, panelPath } = useAuth();
  return (
    <div className="denied-page">
      <div className="denied-card">
        <div className="denied-icon" aria-hidden="true">⛔</div>
        <h1>Access denied</h1>
        <p className="muted">
          You are signed in as <strong>{user.full_name}</strong> ({user.role}). This area belongs to a different panel.
        </p>
        <Link to={`${panelPath}/dashboard`} className="btn btn-primary">Go to my panel</Link>
      </div>
    </div>
  );
}

// Lets a page through only if the user is logged in AND has the given role.
function RequireRole({ role, children }) {
  const { user, checking } = useAuth();
  if (checking) return <div className="page-loading">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) return <AccessDenied />;
  return children;
}

// Sends "/" and any unknown address to the right panel (or to login).
function HomeRedirect() {
  const { user, panelPath, checking } = useAuth();
  if (checking) return <div className="page-loading">Loading…</div>;
  return <Navigate to={user ? `${panelPath}/dashboard` : "/login"} replace />;
}

// All page routes.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      {/* ---------------- Admin panel ---------------- */}
      <Route path="/admin" element={<RequireRole role="admin"><Layout /></RequireRole>}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="board" element={<BoardPage />} />
        <Route path="issues" element={<IssuesPage />} />
        <Route path="calendar" element={<CalendarPage />} />
        <Route path="employees" element={<EmployeesPage />} />
        <Route path="nutanix" element={<NutanixOpsPage />} />
        <Route path="activity" element={<ActivityPage />} />
        <Route path="leaderboard" element={<LeaderboardPage />} />
      </Route>

      {/* ---------------- Employee panel ---------------- */}
      <Route path="/employee" element={<RequireRole role="employee"><Layout /></RequireRole>}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="board" element={<BoardPage />} />
        <Route path="issues" element={<IssuesPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="calendar" element={<CalendarPage />} />
        <Route path="leaderboard" element={<LeaderboardPage />} />
      </Route>

      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  );
}
