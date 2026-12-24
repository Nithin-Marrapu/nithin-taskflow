/** Login screen. After logging in, everyone lands on the dashboard of their own panel. */
import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { ErrorBox } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// Email + password form. Already logged in? Go straight to the dashboard.
export default function LoginPage() {
  const { user, panelPath, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to={`${panelPath}/dashboard`} replace />;

  // Try to log in; show the server's message if it fails.
  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const loggedIn = await login(email.trim(), password);
      // Each role lands in its own panel.
      navigate(loggedIn.role === "admin" ? "/admin/dashboard" : "/employee/dashboard");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="brand brand-large">
          <span className="brand-mark">✓</span>
          <span>TaskFlow</span>
        </div>
        <p className="muted">Organise projects and track your team’s work.</p>
        <div className="season-greeting">🎄 Merry Christmas from the TaskFlow team 🎄</div>

        <ErrorBox message={error} />

        <label className="field">
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </label>
        <label className="field">
          <span>Password</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? "Signing in…" : "Sign in"}
        </button>

        <div className="demo-hint">
          <strong>Demo accounts</strong>
          <div>Admin: admin@company.com / Admin@123</div>
          <div>Employee: ravi@company.com / Employee@123</div>
        </div>
      </form>
    </div>
  );
}
