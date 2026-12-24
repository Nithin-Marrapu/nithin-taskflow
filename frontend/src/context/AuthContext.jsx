/**
 * Keeps track of who is logged in, for the whole app.
 *
 * Any component can call `useAuth()` to get:
 *   user     → the logged-in user (or null)
 *   isAdmin  → true for admins, used to show the admin panel
 *   panelPath → "/admin" or "/employee": the start of every URL in the user's own panel
 *   login()  → log in with email + password
 *   logout() → forget the token and go back to the login page
 */
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { authApi } from "../api/index.js";
import { tokenStore } from "../api/client.js";

const AuthContext = createContext(null);

// Wraps the whole app so every page can read the logged-in user.
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true); // true while we check a saved token on page load

  // Forget the token and the user; the router then shows the login page.
  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
  }, []);

  // On page load: if a token was saved, ask the API who it belongs to.
  useEffect(() => {
    if (!tokenStore.get()) {
      setChecking(false);
      return;
    }
    authApi
      .me()
      .then(setUser)
      .catch(logout)
      .finally(() => setChecking(false));
  }, [logout]);

  // The API client fires this event when the token expires.
  useEffect(() => {
    window.addEventListener("taskflow:logout", logout);
    return () => window.removeEventListener("taskflow:logout", logout);
  }, [logout]);

  // Log in, save the token for later visits, and remember the user.
  const login = async (email, password) => {
    const result = await authApi.login(email, password);
    tokenStore.set(result.access_token);
    setUser(result.user);
    return result.user;
  };

  // Each role has its own panel with its own URL prefix: /admin/... or /employee/...
  const isAdmin = user?.role === "admin";
  const panelPath = isAdmin ? "/admin" : "/employee";

  const value = { user, isAdmin, panelPath, checking, login, logout };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// Shortcut for components: const { user, isAdmin } = useAuth();
export function useAuth() {
  return useContext(AuthContext);
}
