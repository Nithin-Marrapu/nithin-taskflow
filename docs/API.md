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

### Health
`GET /health` → `{"status": "ok", "database": "connected"}` (used by Docker health checks).
