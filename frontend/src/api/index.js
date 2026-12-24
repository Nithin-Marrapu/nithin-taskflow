/**
 * One function per API endpoint.
 * Pages call these instead of writing URLs by hand, so every URL lives in one place.
 */
import { request, toQuery } from "./client.js";

export const authApi = {
  login: (email, password) => request("/api/auth/login", { method: "POST", form: { username: email, password } }),
  me: () => request("/api/auth/me"),
};

export const dashboardApi = {
  summary: () => request("/api/dashboard"),
};

export const leaderboardApi = {
  get: (period = "month") => request(`/api/leaderboard${toQuery({ period })}`),
};

export const projectsApi = {
  list: (params = {}) => request(`/api/projects${toQuery(params)}`),
  get: (id) => request(`/api/projects/${id}`),
  create: (data) => request("/api/projects", { method: "POST", body: data }),
  update: (id, data) => request(`/api/projects/${id}`, { method: "PATCH", body: data }),
  remove: (id) => request(`/api/projects/${id}`, { method: "DELETE" }),
};

export const tasksApi = {
  /** List tasks. Pass projectId to get one project's tasks; filters go in `params`. */
  list: (params = {}, projectId = null) =>
    request(projectId ? `/api/projects/${projectId}/tasks${toQuery(params)}` : `/api/tasks${toQuery(params)}`),
  get: (id) => request(`/api/tasks/${id}`),
  create: (projectId, data) => request(`/api/projects/${projectId}/tasks`, { method: "POST", body: data }),
  update: (id, data) => request(`/api/tasks/${id}`, { method: "PATCH", body: data }),
  remove: (id) => request(`/api/tasks/${id}`, { method: "DELETE" }),
  activity: (id) => request(`/api/tasks/${id}/activity`),
};

export const usersApi = {
  list: (params = {}) => request(`/api/users${toQuery(params)}`),
  create: (data) => request("/api/users", { method: "POST", body: data }),
  update: (id, data) => request(`/api/users/${id}`, { method: "PATCH", body: data }),
  deactivate: (id) => request(`/api/users/${id}`, { method: "DELETE" }),
};
