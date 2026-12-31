# API reference

Base URL: `http://<host>/api` (Docker) or `http://localhost:8000/api` (local).
Live, clickable docs: **`/docs`**. Import [`openapi.json`](openapi.json) into Postman to get every request ready-made.

## Authentication

Every endpoint except login and health needs a token:

```bash
# 1. Log in (form fields, as OAuth2 expects)
curl -X POST http://localhost:8000/api/auth/login \
  -d "username=admin@company.com&password=Admin@123"
# → {"access_token": "eyJ...", "token_type": "bearer", "user": {...}}

# 2. Send the token on every request
curl http://localhost:8000/api/projects -H "Authorization: Bearer eyJ..."
```

Tokens expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 8 hours).

## Errors

All errors have the same shape:

| Code | Meaning | Example `detail` |
|---|---|---|
| 401 | Not logged in / bad token | `"Invalid authentication token."` |
| 403 | Logged in, not allowed | `"Only admins can do this"` |
| 404 | Record doesn't exist (or isn't yours) | `"Project 42 not found"` |
| 409 | Duplicate | `"A project named 'Website' already exists"` |
| 422 | Invalid input or broken rule | list of field errors, or `"Tasks can only be assigned to employees"` |

## Endpoints

### Auth
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/auth/login` | form: `username`, `password` | token + user |
| GET | `/auth/me` | — | current user |

### Users (admin only)
| Method | Path | Notes |
|---|---|---|
| GET | `/users?role=employee&active_only=true` | Both filters optional |
| POST | `/users` | `{full_name, email, password (≥8), role?, job_title?}` |
| GET | `/users/{id}` | |
| PATCH | `/users/{id}` | Any of the create fields, plus `is_active` |
| DELETE | `/users/{id}` | Deactivates (keeps history) |

### Projects
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/projects?search=pay&status=active` | all | Employees: only projects with their tasks |
| POST | `/projects` | admin | `{name, description?, status?, deadline?}` |
| GET | `/projects/{id}` | all | Includes `task_count`, `completed_count`, `progress_percent` |
| PATCH | `/projects/{id}` | admin | Only fields sent are changed |
| DELETE | `/projects/{id}` | admin | Also deletes its tasks. Returns 204 |
| GET | `/projects/{id}/tasks` | all | Same filters as `/tasks` |
| POST | `/projects/{id}/tasks` | admin | Create a task (see below) |

### Tasks
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/tasks` | all | Filters below. Employees only get their own |
| GET | `/tasks/{id}` | all | 404 if it's not yours (employee) |
| PATCH | `/tasks/{id}` | all | Admin: any field. Employee: `{status}` only |
| DELETE | `/tasks/{id}` | admin | Returns 204 |
| GET | `/tasks/{id}/activity` | all | History, newest first |

**Create task body:**
```json
{
  "title": "Build login API",
  "description": "JWT based",
  "priority": "high",
  "status": "todo",
  "assignee_id": 3,
  "due_date": "2027-01-15"
}
```
Only `title` is required. `assignee_id` must be an active employee. `due_date` can't be in the past.

**Task list filters (all optional):**

| Param | Values | Example |
|---|---|---|
| `status` | `todo`, `in_progress`, `completed` | `status=in_progress` |
| `priority` | `low`, `medium`, `high` | `priority=high` |
| `assignee_id` | user id, or `0` for unassigned | `assignee_id=3` |
| `search` | text in title or description | `search=login` |
| `overdue_only` | `true` / `false` | `overdue_only=true` |
| `project_id` | project id | `project_id=1` |
| `sort_by` | `created_at`, `priority`, `due_date` | `sort_by=priority` |
| `order` | `asc`, `desc` | `order=desc` |
| `limit`, `offset` | paging (limit 1–200) | `limit=20&offset=40` |

Response: `{"items": [...], "total": 134}`.

### Dashboard
`GET /dashboard`:
```json
{
  "total_projects": 3,
  "total_tasks": 10,
  "todo_tasks": 5,
  "in_progress_tasks": 2,
  "completed_tasks": 3,
  "pending_tasks": 7,
  "overdue_tasks": 1,
  "completion_rate": 30,
  "tasks_by_employee": [
    {"user_id": 4, "full_name": "Arjun Reddy", "total": 3, "todo": 1, "in_progress": 0, "completed": 2},
    {"user_id": null, "full_name": "Unassigned", "total": 1, "todo": 1, "in_progress": 0, "completed": 0}
  ]
}
```
Admins get company-wide numbers; employees get their own.

### Leaderboard
`GET /leaderboard?period=month` (`week`, `month` or `all`; default `month`). Visible to everyone.

Scoring: completed high = 3, medium = 2, low = 1, plus +1 when finished on or before the due date.
Ties share a rank. Badges: `top_performer`, `always_on_time` (every dated task on time, 2+), `high_priority_hero` (2+ high-priority tasks).

```json
{
  "period": "month",
  "points_per_priority": {"high": 3, "medium": 2, "low": 1},
  "on_time_bonus": 1,
  "entries": [
    {"rank": 1, "user_id": 3, "full_name": "Priya Sharma", "points": 7, "completed": 2,
     "on_time": 1, "on_time_rate": 50, "high_priority_completed": 2,
     "badges": ["top_performer", "high_priority_hero"]}
  ]
}
```

### Comments
`GET /tasks/{id}/comments` → oldest first. `POST /tasks/{id}/comments` with `{"body": "@ravi can you check?"}` → 201.
Anyone who can see the task can comment. `@firstname` (or the first part of their email) notifies that person,
but only if they can open the task. The assignee and the task's creator are notified about every comment.
```json
{"id": 7, "task_id": 2, "author_id": 1, "author_name": "System Admin", "body": "@ravi can you check?", "created_at": "2026-12-28T09:10:00Z"}
```

### Notifications
`GET /notifications` → your latest 30 and the unread count. Opening it also creates "due soon" (today/tomorrow)
and "overdue" reminders for your open tasks, once per task.
```json
{"items": [{"id": 3, "kind": "assigned", "message": "System Admin assigned you \"Fix payment bug\"",
            "task_id": 15, "is_read": false, "created_at": "2026-12-28T09:12:00Z"}],
 "unread_count": 1}
```
Kinds: `assigned`, `status_changed` (admins: an employee moved a task), `comment`, `mention`, `due_soon`, `overdue`.
`POST /notifications/{id}/read` marks one as read (404 for someone else's); `POST /notifications/read-all` → `{"marked_read": 3}`.

### Live updates (WebSocket)
Connect to `ws://<host>/api/ws?token=<JWT>` (`wss://` on HTTPS). Invalid or expired tokens are refused.
The server sends small JSON events; the browser reloads what changed:
```json
{"type": "task_changed", "task_id": 15}
{"type": "comment", "task_id": 15}
{"type": "notification"}
```
Send `ping` to get `{"type": "pong"}` (the frontend does this every 25 s to keep the connection open).
Who receives `task_changed`: all admins, the task's assignee and its previous assignee.

### AI helper
`POST /ai/task-draft` (admin) with `{"text": "Fix login bug, high priority, Ravi, due Friday", "project_id": null}`:
```json
{"title": "Fix login bug", "priority": "high", "due_date": "2027-01-01", "assignee_id": 2,
 "assignee_name": "Ravi Kumar", "project_id": null, "project_name": null, "source": "rules"}
```
Nothing is saved: the frontend opens the task form with these values. Understands priorities (urgent/high/low...),
dates (today, tomorrow, Friday, next week, in 3 days, 2027-01-15, 15/01/2027), employee names and project names.

`GET /ai/projects/{id}/summary` → `{"project_id": 1, "summary": "...", "highlights": ["..."], "source": "rules"}`.

`source` is `"ollama"` when a local LLM answered (set `OLLAMA_URL`), otherwise `"rules"`. If Ollama is slow or down,
the rules are used automatically.

### Kairo Assistant
`POST /assistant/chat` with the recent conversation (up to 20 messages, last one = the question):
```json
{"messages": [{"role": "user", "content": "What should I work on next?"}]}
```
→
```json
{"reply": "Start with \"Fix date picker bug\" (it's overdue). You have 3 open tasks.",
 "tasks": [ /* TaskOut objects, up to 8, shown as cards */ ],
 "actions": [{"kind": "update_status", "label": "Mark \"Fix date picker bug\" as In Progress",
              "task_id": 8, "status": "in_progress", "draft": null}],
 "source": "rules"}
```
Actions are only suggestions: `update_status` → the browser calls `PATCH /tasks/{id}` when the user confirms;
`create_task` carries a `draft` (same shape as `/ai/task-draft`) that opens the task form. The assistant only sees
what the user may see. With `OLLAMA_URL` set it uses Ollama's `/api/chat` with tool calling (tools: `find_tasks`,
`next_tasks`, `project_summary`, `team_workload`, `propose_task`, `propose_status`); otherwise, or if Ollama fails,
built-in rules answer and `source` is `"rules"`.

### Nutanix integration
Demo mode (no `PRISM_URL`) uses sample data; live mode calls Prism Central with basic auth.

`POST /infra/sync` (admin) →
```json
{"new_alerts": 2, "resolved": 1, "mode": "live", "synced_at": "2026-12-28T11:05:00Z"}
```
Each new alert becomes a task in the **Nutanix Ops** project: title `[CRITICAL] <alert>`,
critical → high priority due today, warning → medium due in 2 days, info → low due in 7 days. Alerts that Prism no
longer lists as unresolved close their task (status `done`).

`GET /infra/alerts` (admin) → list of `{id, external_id, title, severity, entity, state, task_id, assignee_name,
first_seen, resolved_at}`.

`POST /infra/tasks/{task_id}/runbook` (admin or the task's assignee):
```json
{"runbook_id": "rb-list-vms", "variables": {"vm_name": "db-01"}}
```
→ `{"ok": true, "summary": "SUCCESS: VM 'db-01' found (power state ON).", "runbook_name": "NM_ListandCheck_VM"}`.
The run and its result are added to the task as a comment, so everyone watching sees it live.

Prism endpoints used (live mode): `GET /api/monitoring/v4.0/serviceability/alerts` (filter `isResolved eq false`),
`POST /api/nutanix/v3/runbooks/list`, `POST /api/nutanix/v3/runbooks/{uuid}/execute`,
`GET /api/nutanix/v3/runbooks/runlogs/{id}`.

### Cluster health
`GET /infra/health` (admin) →
```json
{"mode": "live", "vms_total": 148, "vms_on": 131, "open_alerts": 5, "critical_alerts": 1, "error": null,
 "clusters": [{"name": "NX-PROD", "version": "6.10.1", "nodes": 4, "open_alerts": 3, "critical": 1, "status": "critical"}]}
```
Read from `GET /api/clustermgmt/v4.0/config/clusters` (Prism Central itself is left out) and
`GET /api/vmm/v4.0/ahv/config/vms?$limit=1` (the list's `totalAvailableResults`). Cached for 60 seconds. A part that
fails is left empty and named in `error`; the rest still returns.

### Morning brief
`GET /brief` → `{greeting, headline, sections: [{title, icon, items: [{text, task_id}]}], text, source, scope}`.
`scope` is `team` for admins and `personal` for employees; `text` is the same brief as plain text. `source` is `rules`, or
`ollama` when the local LLM rewrote the headline. `POST /brief/teams` (admin) posts it to Teams (422 if Teams is off).

### Assignee suggestions
`GET /users/suggest-assignee?title=Upgrade AOS on NX-DR&project_id=2` (admin) → the top 3:
```json
[{"user_id": 4, "full_name": "Karthik Rao", "job_title": "Cloud Engineer", "score": 7.0, "open_tasks": 4, "best": true,
  "reasons": ["2 similar tasks done", "Job title fits (Cloud Engineer)", "Knows this project (3 tasks)", "4 open tasks"]}]
```
Score: +3 per similar finished task (up to 4), +4 job title fits, +1 per task in the project (up to 3),
−1.5 per open task, −2 per overdue task.

### Audit log
`GET /audit?category=task&actor_id=3&search=moved&date_from=2026-12-01&date_to=2026-12-31&limit=50&offset=0` (admin) →
`{items: [{actor_name, action, category, summary, target_type, target_id, created_at}], total, categories}`.
Categories: `auth` (logins, failed logins), `user`, `project`, `task`, `comment`, `nutanix`. Events are written in the
same commit as the change they describe.

### Microsoft Teams
`GET /teams/status` → `{enabled, last_sent, last_error}`; `POST /teams/test` sends a test card (422 if off or refused).
Messages are Adaptive Cards (`{"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", ...}]}`),
which both Workflows webhooks and classic Incoming Webhooks accept.

### Charts
`GET /dashboard/trends?weeks=8&project_id=` → one row per week (Monday start), oldest first:
`[{"week_start": "2026-12-21", "created": 3, "completed": 5}, ...]`

`GET /projects/{id}/burndown?days=30` → open tasks left at the end of each day, plus an `ideal` straight line
from the first day to zero on the project deadline (`null` if the project has no deadline):
`{"project_id": 1, "deadline": "2027-01-27", "points": [{"day": "2026-12-28", "remaining": 2, "completed": 4, "ideal": 1.0}]}`

### CSV exports
`GET /tasks/export.csv` takes the same filters as `GET /tasks` and returns every match (up to 5000) as a file.
`GET /leaderboard/export.csv?period=month&project_id=&job_title=` returns the ranking.
Cells starting with `= + - @` are prefixed with `'` so they can't run as spreadsheet formulas.

### Health
`GET /health` → `{"status": "ok", "database": "connected"}` (used by Docker health checks).

---

## Phase 2 modules

All paths below are under `/api`.

### Kanban board
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/tasks/board?project_id=&assignee_id=&priority=` | logged in | `{project_id, columns: [{status, label, tasks}]}`: To Do, In Progress, Review, Completed, cards in board order. Employees get only their own cards. Without `project_id`, archived projects are left out |
| PATCH | `/tasks/{id}/move` | admin / own card | `{"status": "review", "before_task_id": 42}` drops the card above card 42; `null` = bottom. 404 for someone else's card, 409 if the project is archived, 422 if card 42 isn't in that project and column |

### Project archive
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/projects?archived=true` | logged in | Archived projects, newest archive first. Each project has `is_archived`, `archived_at`, `archived_by` |
| POST | `/projects/{id}/archive` | admin | 409 if already archived, 422 for Nutanix Ops |
| POST | `/projects/{id}/restore` | admin | 409 if not archived |

### Project members
A member is an employee an admin added to the project, or one with a task in it. Members can open the
project, see and add its files, and see and raise its issues. They still see only their own tasks.

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/projects/{id}/members` | admin or member | `[{user, job_title, added_at, added_by, via_task}]`. `added_at` is empty for people who are members only through a task |
| POST | `/projects/{id}/members` | admin | `{"user_id": 5}`. 404 unknown user, 409 already added or project archived, 422 for admins or deactivated people. Sends a `project_added` notification |
| DELETE | `/projects/{id}/members/{user_id}` | admin | 404 if they weren't added (people with tasks stay members through their tasks), 409 if archived |

### Attachments
Upload with multipart form data, one field named `file`:
```
curl -H "Authorization: Bearer $TOKEN" -F "file=@screenshot.png" http://localhost:8000/api/tasks/7/attachments
```
| Method | Path | Who | Notes |
|---|---|---|---|
| GET / POST | `/tasks/{id}/attachments` | can see the task / admin or assignee | Newest first |
| GET / POST | `/projects/{id}/attachments` | project members / admin | Files on the project itself |
| GET | `/attachments/{id}/download?inline=true` | can see the owner | `inline=true` previews images and PDFs; otherwise a download. `X-Content-Type-Options: nosniff` |
| DELETE | `/attachments/{id}` | uploader or admin | 204; the stored file is removed too |

Errors: 422 for an empty file, a disallowed type, a name/content mismatch or a file over `MAX_UPLOAD_MB`.

### Issues
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/issues?status=&severity=&assignee_id=&search=&open_only=&project_id=` | logged in | `{items, total, counts}`; open before closed, most severe first |
| GET / POST | `/projects/{id}/issues` | members | Raise: `{title, description?, severity?, task_id?, assignee_id?}` |
| GET | `/issues/{id}` | members, reporter, assignee | Includes `allowed_next`: the statuses *you* may move it to |
| PATCH | `/issues/{id}` | admin, reporter | Any of title, description, severity, task_id, assignee_id |
| POST | `/issues/{id}/status` | admin, reporter, assignee | `{"status": "resolved", "note": "Fixed in build 42"}`; the note becomes a comment. Closing: admin or reporter |
| GET / POST | `/issues/{id}/comments` | members | `{body}` |
| GET | `/issues/{id}/history` | members | Newest first |
| DELETE | `/issues/{id}` | admin | 204 |

Lifecycle:
```
open ──► in_progress ──► resolved ──► closed
 │  ▲          │            │  ▲        │
 │  └──────────┘            │  │        │
 ├──────────────────────────┘  │        │   (open → resolved directly)
 └─────────────────────────────┼────────┘   (open → closed: won't fix / duplicate)
          reopen: resolved → open, closed → open
```

### Notifications added in phase 2
| Kind | Sent to | When |
|---|---|---|
| `status_changed` | the task's assignee | someone else changed their task's status (admins still get it when an employee does) |
| `unassigned` | the previous assignee | their task was reassigned or unassigned |
| `issue_created` | admins, the linked task's assignee | an issue is raised |
| `issue_assigned` | the new assignee | an issue is assigned to them |
| `issue_status` | reporter and assignee | an issue changes status |
| `issue_comment` | reporter and assignee | someone comments on an issue |

Issue notifications carry `issue_id`.
