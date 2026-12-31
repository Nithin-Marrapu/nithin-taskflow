/**
 * One function per API endpoint.
 * Pages call these instead of writing URLs by hand, so every URL lives in one place.
 */
import { downloadFile, fetchFileUrl, request, toQuery } from "./client.js";

export const authApi = {
  login: (email, password) => request("/api/auth/login", { method: "POST", form: { username: email, password } }),
  me: () => request("/api/auth/me"),
};

export const dashboardApi = {
  // projectId is optional: pass it to see one project's numbers only.
  summary: (projectId = "") => request(`/api/dashboard${toQuery({ project_id: projectId })}`),
  // Tasks created vs. completed per week, for the chart.
  trends: (projectId = "", weeks = 8) => request(`/api/dashboard/trends${toQuery({ project_id: projectId, weeks })}`),
};

export const leaderboardApi = {
  // filters: { project_id, job_title } — both optional; empty values are left out.
  get: (period = "month", filters = {}) => request(`/api/leaderboard${toQuery({ period, ...filters })}`),
  exportCsv: (period = "month", filters = {}) =>
    downloadFile(`/api/leaderboard/export.csv${toQuery({ period, ...filters })}`, `leaderboard-${period}.csv`),
};

export const projectsApi = {
  list: (params = {}) => request(`/api/projects${toQuery(params)}`),
  get: (id) => request(`/api/projects/${id}`),
  create: (data) => request("/api/projects", { method: "POST", body: data }),
  update: (id, data) => request(`/api/projects/${id}`, { method: "PATCH", body: data }),
  remove: (id) => request(`/api/projects/${id}`, { method: "DELETE" }),
  /** Archive: kept with its tasks, hidden from active lists, read-only. Admins only. */
  archive: (id) => request(`/api/projects/${id}/archive`, { method: "POST" }),
  /** Bring an archived project back to the active list. Admins only. */
  restore: (id) => request(`/api/projects/${id}/restore`, { method: "POST" }),
  /** Everyone who can see the project: added members and people with tasks there. */
  members: (id) => request(`/api/projects/${id}/members`),
  /** Add an employee to a project (admins only). Returns the new member list. */
  addMember: (id, userId) => request(`/api/projects/${id}/members`, { method: "POST", body: { user_id: userId } }),
  /** Remove someone who was added (admins only). Returns the new member list. */
  removeMember: (id, userId) => request(`/api/projects/${id}/members/${userId}`, { method: "DELETE" }),
  burndown: (id, days = 30) => request(`/api/projects/${id}/burndown${toQuery({ days })}`),
};

export const tasksApi = {
  /** List tasks. Pass projectId to get one project's tasks; filters go in `params`. */
  list: (params = {}, projectId = null) =>
    request(projectId ? `/api/projects/${projectId}/tasks${toQuery(params)}` : `/api/tasks${toQuery(params)}`),
  get: (id) => request(`/api/tasks/${id}`),
  create: (projectId, data) => request(`/api/projects/${projectId}/tasks`, { method: "POST", body: data }),
  update: (id, data) => request(`/api/tasks/${id}`, { method: "PATCH", body: data }),
  /** Kanban board: { columns: [{ status, label, tasks }] }, filtered by project / assignee / priority. */
  board: (filters = {}) => request(`/api/tasks/board${toQuery(filters)}`),
  /** Drag-and-drop: put a card in `status`, above `before_task_id` (null = bottom). */
  move: (id, data) => request(`/api/tasks/${id}/move`, { method: "PATCH", body: data }),
  remove: (id) => request(`/api/tasks/${id}`, { method: "DELETE" }),
  activity: (id) => request(`/api/tasks/${id}/activity`),
  comments: (id) => request(`/api/tasks/${id}/comments`),
  addComment: (id, body) => request(`/api/tasks/${id}/comments`, { method: "POST", body: { body } }),
  /** Download the tasks matching `filters` as tasks.csv (paging is ignored: all matches). */
  exportCsv: (filters = {}) => {
    const { limit, offset, ...rest } = filters; // eslint-disable-line no-unused-vars
    return downloadFile(`/api/tasks/export.csv${toQuery(rest)}`, "tasks.csv");
  },
};

export const notificationsApi = {
  list: () => request("/api/notifications"),
  markRead: (id) => request(`/api/notifications/${id}/read`, { method: "POST" }),
  markAllRead: () => request("/api/notifications/read-all", { method: "POST" }),
};

export const assistantApi = {
  /** Send the conversation ([{role, content}, ...]); get {reply, tasks, actions, source}. */
  chat: (messages) => request("/api/assistant/chat", { method: "POST", body: { messages } }),
};

export const infraApi = {
  status: () => request("/api/infra/status"),
  /** Cluster health card: clusters, AOS versions, nodes, VM totals, open alerts. */
  health: () => request("/api/infra/health"),
  alerts: () => request("/api/infra/alerts"),
  sync: () => request("/api/infra/sync", { method: "POST" }),
  simulateAlert: () => request("/api/infra/demo/alert", { method: "POST" }),
  resolve: (alertId) => request(`/api/infra/alerts/${alertId}/resolve`, { method: "POST" }),
  runbooks: () => request("/api/infra/runbooks"),
  /** Run a runbook from a task: variables = {vm_name: "web-01"}; the result is also posted as a comment. */
  runRunbook: (taskId, runbookId, variables) =>
    request(`/api/infra/tasks/${taskId}/runbook`, { method: "POST", body: { runbook_id: runbookId, variables } }),
};

export const aiApi = {
  /** Sentence → filled-in task (nothing saved). */
  draftTask: (text, projectId = null) =>
    request("/api/ai/task-draft", { method: "POST", body: { text, project_id: projectId } }),
  projectSummary: (projectId) => request(`/api/ai/projects/${projectId}/summary`),
};

export const usersApi = {
  list: (params = {}) => request(`/api/users${toQuery(params)}`),
  create: (data) => request("/api/users", { method: "POST", body: data }),
  update: (id, data) => request(`/api/users/${id}`, { method: "PATCH", body: data }),
  deactivate: (id) => request(`/api/users/${id}`, { method: "DELETE" }),
  /** Who should get a task with this title? Top 3 with reasons. */
  suggestAssignee: (title, projectId = "") =>
    request(`/api/users/suggest-assignee${toQuery({ title, project_id: projectId })}`),
};

export const auditApi = {
  /** The audit log, newest first. params: actor_id, category, search, date_from, date_to, limit, offset. */
  list: (params = {}) => request(`/api/audit${toQuery(params)}`),
};

export const briefApi = {
  /** Today's brief: team view for admins, personal for employees. */
  get: () => request("/api/brief"),
  /** Post the team brief to the Teams channel (admin). */
  sendToTeams: () => request("/api/brief/teams", { method: "POST" }),
};

export const teamsApi = {
  status: () => request("/api/teams/status"),
  test: () => request("/api/teams/test", { method: "POST" }),
};

/** Files on projects and tasks. `owner` is { taskId } or { projectId }. */
export const attachmentsApi = {
  list: ({ taskId, projectId }) =>
    request(taskId ? `/api/tasks/${taskId}/attachments` : `/api/projects/${projectId}/attachments`),
  upload: ({ taskId, projectId }, file) =>
    request(taskId ? `/api/tasks/${taskId}/attachments` : `/api/projects/${projectId}/attachments`, {
      method: "POST",
      file,
    }),
  remove: (id) => request(`/api/attachments/${id}`, { method: "DELETE" }),
  download: (attachment) => downloadFile(attachment.download_url, attachment.original_name),
  /** A temporary blob: URL to show an image or PDF in the page. */
  previewUrl: (attachment) => fetchFileUrl(`${attachment.download_url}?inline=true`),
};

/** Issue tracking. */
export const issuesApi = {
  /** Issues across projects (or one, with project_id): { items, total, counts }. */
  list: (filters = {}) => request(`/api/issues${toQuery(filters)}`),
  forProject: (projectId, filters = {}) => request(`/api/projects/${projectId}/issues${toQuery(filters)}`),
  create: (projectId, data) => request(`/api/projects/${projectId}/issues`, { method: "POST", body: data }),
  get: (id) => request(`/api/issues/${id}`),
  update: (id, data) => request(`/api/issues/${id}`, { method: "PATCH", body: data }),
  /** Move along the lifecycle; `note` is added as a comment. */
  setStatus: (id, status, note) => request(`/api/issues/${id}/status`, { method: "POST", body: { status, note } }),
  comments: (id) => request(`/api/issues/${id}/comments`),
  addComment: (id, body) => request(`/api/issues/${id}/comments`, { method: "POST", body: { body } }),
  history: (id) => request(`/api/issues/${id}/history`),
  remove: (id) => request(`/api/issues/${id}`, { method: "DELETE" }),
};
