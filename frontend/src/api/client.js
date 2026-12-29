/**
 * Low-level HTTP helper used by every API call.
 *
 * - Adds the JWT token to each request.
 * - Converts JSON in and out.
 * - Turns any error reply into a readable message (ApiError).
 * - If the server says 401 (not logged in), tells the app to log out.
 */

const TOKEN_KEY = "taskflow_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

/** An error with the HTTP status and a message that can be shown to the user. */
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/**
 * FastAPI returns errors in two shapes:
 *   {"detail": "Project 4 not found"}                      → our own errors
 *   {"detail": [{"loc": [...,"title"], "msg": "..."}]}       → validation errors
 * This turns either one into a single readable sentence.
 */
function readErrorMessage(body, status) {
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((err) => {
        const field = err.loc?.[err.loc.length - 1];
        const message = (err.msg || "").replace(/^Value error, /, "");
        return field ? `${field}: ${message}` : message;
      })
      .join("; ");
  }
  return `Request failed (${status})`;
}

/**
 * Send a request to the API.
 * @param {string} path      e.g. "/api/projects"
 * @param {object} options   { method, body, form, file } — `form` sends form fields (used by login),
 *                           `file` uploads one File as multipart form data (attachments)
 */
export async function request(path, { method = "GET", body, form, file } = {}) {
  const headers = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (file) {
    // The browser sets the multipart Content-Type (with its boundary) by itself.
    payload = new FormData();
    payload.append("file", file);
  } else if (form) {
    payload = new URLSearchParams(form);
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const response = await fetch(path, { method, headers, body: payload });

  // 204 No Content (e.g. after delete) has no body to read.
  if (response.status === 204) return null;

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && token) {
      tokenStore.clear();
      window.dispatchEvent(new Event("taskflow:logout"));
    }
    throw new ApiError(response.status, readErrorMessage(data, response.status));
  }
  return data;
}

/** Build "?a=1&b=2", skipping empty values so the API only gets filters that are set. */
export function toQuery(params) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") query.append(key, value);
  });
  const text = query.toString();
  return text ? `?${text}` : "";
}

/**
 * Download a file from the API (e.g. a CSV export) and save it in the browser.
 * A normal <a href> can't send our login token, so we fetch it ourselves and
 * hand the browser a temporary link to the downloaded data.
 */
/**
 * Fetch a file with the login token and return a temporary blob: URL for it
 * (used to preview images and PDFs). Call URL.revokeObjectURL(url) when done.
 */
export async function fetchFileUrl(path) {
  const token = tokenStore.get();
  const response = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, readErrorMessage(data, response.status));
  }
  return URL.createObjectURL(await response.blob());
}

export async function downloadFile(path, filename) {
  const token = tokenStore.get();
  const response = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, readErrorMessage(data, response.status));
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
