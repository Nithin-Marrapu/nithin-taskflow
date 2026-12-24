/**
 * Page routing.
 *
 * Everyone:        /login, /dashboard, /projects, /projects/:id, /tasks
 * Admins only:     /employees
 *
 * The same pages serve both panels: they check `isAdmin` and show admin
 * controls (create, edit, delete, assign) or the employee view (my work, status updates).
 */
import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import EmployeesPage from "./pages/EmployeesPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ProjectDetailPage from "./pages/ProjectDetailPage.jsx";
import ProjectsPage from "./pages/ProjectsPage.jsx";
import TasksPage from "./pages/TasksPage.jsx";

/** Only lets logged-in users through; admin-only pages also check the role. */
function RequireAuth({ children, adminOnly = false }) {
  const { user, isAdmin, checking } = useAuth();
  if (checking) return <div className="page-loading">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (adminOnly && !isAdmin) return <Navigate to="/dashboard" replace />;
  return children;
}

// All page routes. Every route except /login sits inside the Layout and needs a login.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/projects" element={<ProjectsPage />} />
        <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="/tasks" element={<TasksPage />} />
        <Route
          path="/employees"
          element={
            <RequireAuth adminOnly>
              <EmployeesPage />
            </RequireAuth>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
