# Architecture

## System overview

```mermaid
flowchart LR
    U[Browser] -->|http://host| N[nginx container<br/>React build]
    N -->|/api/*| B[FastAPI container]
    B --> D[(PostgreSQL or MySQL)]
```

In Docker, the browser only talks to nginx. nginx serves the React files and forwards anything under
`/api` to the FastAPI container. That keeps one address for everything, so there is no CORS setup.

## Backend layers

| Layer | Folder | Responsibility | Knows about HTTP? |
|---|---|---|---|
| Routes | `app/api/routes/` | Read the request, call a service, return the response | Yes |
| Dependencies | `app/api/deps.py` | Database session per request, "must be logged in", "must be admin" | Yes |
| Schemas | `app/schemas/` | Validate input, shape output (never returns passwords) | No |
| Services | `app/services/` | Business rules and permissions | No |
| Models | `app/models/` | Tables, relationships, constraints | No |
| Core | `app/core/` | Settings, database engine, JWT/bcrypt, error types | No |

Because services don't know about HTTP, the same rules could be reused by a CLI or a background job.

### OOP used
- `BaseService`: shared `db` session and a `_get_or_404()` helper. `UserService`, `ProjectService`,
  `TaskService` and `DashboardService` inherit from it.
- `TimestampMixin`: adds `created_at` / `updated_at` to any model.
- `AppError` hierarchy: `NotFoundError`, `ConflictError`, `PermissionDeniedError`, `AuthenticationError`,
  `BusinessRuleError`. One handler maps them to HTTP codes.
- `TaskFilters` dataclass: bundles ten filter/sort options into one object.

## Database

### Tables and constraints

| Table | Important constraints |
|---|---|
| `users` | `email` unique (and compared case-insensitively), `role` limited to admin/employee |
| `projects` | `name` unique, `status` limited to active/on_hold/completed, `created_by_id` → users (SET NULL) |
| `tasks` | `project_id` → projects (**CASCADE**), `assignee_id` → users (**SET NULL**), `title` CHECK not empty, `status` and `priority` limited to allowed values |
| `task_activities` | `task_id` → tasks (CASCADE), `actor_id` → users (SET NULL) |
| `tasks.position` | Card order inside a Kanban column (per project + status), index `(project_id, status, position)` |
| `projects.archived_at / archived_by_id` | Set while archived; `archived_by_id` → users (SET NULL) |
| `attachments` | `project_id` → projects or `task_id` → tasks (both CASCADE, exactly one set: checked in the service because MySQL forbids CHECK on cascading FK columns), `storage_key` unique, `uploaded_by_id` → users (SET NULL) |
| `issues` | `project_id` → projects (CASCADE), `task_id` → tasks (SET NULL), `reporter_id`/`assignee_id` → users (SET NULL), `title` CHECK not empty, `severity`/`status` limited to allowed values, index `(project_id, status)` |
| `issue_comments`, `issue_events` | `issue_id` → issues (CASCADE), author/actor → users (SET NULL) |
| `notifications.issue_id` | → issues (SET NULL), so issue notifications open the issue |

**Indexes:** `users.email`, `tasks.project_id`, `tasks.status`, `tasks.assignee_id`, and a combined
`(project_id, status)` index for the project page's most common query.

### Migrations
The schema is built by Alembic migrations in `backend/migrations/versions/`, applied automatically at
start-up (`run_migrations()` in `app/core/database.py`). A database created before migrations existed
is detected and "stamped" as up to date instead of rebuilt. `tests/test_migrations.py` fails if a model
changes without a matching migration.

### Why these choices
- **CASCADE on project → tasks:** a task has no meaning without its project.
- **SET NULL on assignee:** if a user record is ever removed, their tasks stay and show as unassigned.
  In practice the app deactivates users instead, so history stays complete.
- **Enums as strings:** stored as short VARCHARs (not database ENUM types), so the schema is the same on
  PostgreSQL, MySQL and SQLite.
- **`completed_at`:** set automatically when a task is completed and cleared if reopened. Useful for
  future reports such as average completion time.

## Permissions

| Action | Admin | Employee |
|---|---|---|
| View dashboard | Whole company | Own tasks only |
| View projects | All | Only projects containing their tasks |
| Create / edit / delete projects | ✓ | ✗ (403) |
| Create / delete tasks, assign people | ✓ | ✗ (403) |
| Edit task fields | All fields | Status only, own tasks only |
| View a task assigned to someone else | ✓ | ✗ (404, existence not revealed) |
| Manage employees | ✓ | ✗ (403) |
| Move cards on the board | Any card | Own cards only (others: 404) |
| Archive / restore projects | ✓ | ✗ (403) |
| Upload files | Projects and tasks | Own tasks only |
| Delete files | Any | Files they uploaded |
| Raise / comment on issues | ✓ | In projects where they have a task |
| Edit or assign an issue | ✓ | Issues they raised |
| Change issue status | ✓ | Issues they raised or own (closing: only the reporter) |
| Delete issues | ✓ | ✗ (403) |

Rules are enforced in the services. The frontend hides buttons for convenience only.

### Business rules checked
- Tasks can only be assigned to **active employees** (not admins, not deactivated users).
- New tasks can't have a due date in the past.
- Project names and user emails are unique, ignoring upper/lower case.
- Admins can't deactivate or demote their own account (prevents locking everyone out).
- Archived projects are read-only: creating, editing, moving, deleting or commenting on their tasks,
  files and issues returns **409** with "restore it to make changes". The Nutanix Ops project can't be archived.
- A dropped card's `before_task_id` must be in the same project and target column (422 otherwise).
- Files: PNG, JPEG, GIF, WebP or PDF only, detected from the bytes; the extension must match; ≤ `MAX_UPLOAD_MB`.
- Issues follow `ISSUE_TRANSITIONS`; an issue's assignee must be a member of its project; a linked task
  must be in the same project.

## Performance notes
- Project progress for a whole list comes from **one grouped query** (`GROUP BY project_id, status`),
  not one query per project.
- Task lists load the related project and assignee in the same query (`joinedload`).
- Filtering, searching, sorting and paging all happen in SQL.
- Priority is sorted with a `CASE` expression so the order is high → medium → low, not alphabetical.

## Frontend

Two separate panels, each under its own URL prefix:

| Panel | URLs | Pages |
|---|---|---|
| Admin (green) | `/admin/dashboard`, `/admin/projects`, `/admin/projects/:id`, `/admin/tasks`, `/admin/employees` | Everything |
| Employee (red) | `/employee/dashboard`, `/employee/board`, `/employee/projects`, `/employee/projects/:id`, `/employee/tasks` | Own work only, plus a drag-and-drop Kanban board |

`RequireRole` in `App.jsx` shows an "Access denied" page if the logged-in role doesn't match the panel.
After login each user is sent to their own panel. This is the visible layer only; the API enforces the same rules.


| Folder | Contents |
|---|---|
| `src/api/` | `client.js` (fetch wrapper: token, JSON, readable errors) and one function per endpoint |
| `src/context/AuthContext.jsx` | Logged-in user, `isAdmin`, `login()`, `logout()` |
| `src/components/` | Layout (role-based sidebar), `TaskList` (filters, table, paging), forms, badges, modal |
| `src/pages/` | Login, Dashboard, Projects, Project detail, Tasks, Employees |

One `TaskList` component serves three screens (a project's tasks, admin "All tasks", employee
"My tasks"). The API returns only an employee's own tasks, so the component doesn't need special logic.

## Live updates, notifications and the AI helper

```
Browser ──WebSocket /api/ws?token=JWT──► RealtimeHub (app/core/realtime.py)
   ▲                                          ▲
   │ {"type": "task_changed", "task_id": 5}  │ hub.publish([user ids], event)
   │                                          │
   └── reloads the board / list / bell   TaskService / CommentService (after commit)
```

- **Who gets an event:** all admins, the task's assignee and its previous assignee. Comments also reach anyone
  viewing that task, and notification events reach only the people notified.
- **Thread safety:** routes are sync functions running in worker threads; WebSockets live on the event loop.
  `publish` hands each event to the loop with `call_soon_threadsafe`.
- **Scaling note:** connections are held in this process's memory, so this suits one backend process.
  With several processes, put Redis pub/sub between them (each process subscribes and forwards to its sockets).
- **Notifications** are rows in the `notifications` table, created in the same commit as the change that caused
  them. Due-date reminders are created when the user opens the bell, so no scheduler is needed.
- **AI helper:** `AiService` parses sentences with regular expressions (always available) and, when `OLLAMA_URL`
  is set, asks a local LLM. LLM answers are validated against real data (real active employee, date not in the
  past, valid priority) and nothing is saved until a person confirms the form.
- **Charts** are computed in Python from `created_at` / `completed_at`, because grouping by week differs between
  PostgreSQL, MySQL and SQLite. Only two columns per task are loaded.

## Kairo Assistant

`services/assistant_service.py` gives the assistant six tools (find tasks, next tasks, project summary, team workload,
propose task, propose status). With Ollama, the model receives the question plus the tool descriptions, asks for tools
by name, we run them **as the logged-in user** and send the results back (up to 4 rounds), then it writes a short answer.
Without Ollama, regular-expression rules map common questions to the same tools. Tools that would change data only
return **actions**; the user confirms and the browser calls the normal endpoints, so every permission check still applies.

## Nutanix integration

```
Prism Central ──(REST, every 2 min)──► PrismClient ──► InfraService.sync() ──► Task + InfraAlert rows
                                                                    │
                                    notifications + live board ◄────┘
Task details ──► "Run runbook" ──► InfraService.run_runbook() ──► PrismClient.run_runbook() ──► comment on the task
```

- `app/integrations/prism.py`: the only code that talks to Nutanix. `PrismClient` (real REST calls) and `DemoPrism`
  (sample data) have the same methods, so `get_prism()` picks one and nothing else needs to know which.
- `app/services/infra_service.py`: business rules. An alert is matched to a task by its Prism id (`external_id`), so a
  sync never creates duplicates. The assignee is chosen by job-title keywords, then the fewest open tasks.
- `app/main.py`: in live mode a background loop calls `sync()` every `PRISM_SYNC_MINUTES`. The blocking HTTP calls run in
  a worker thread (`asyncio.to_thread`) so the API stays responsive.
- Credentials only live in `.env`; SSL verification is off by default because Prism usually has a self-signed certificate.

## Activity log, suggestions, morning brief, Teams

- **Audit log** (`models/audit.py`, `services/audit_service.py`): `record_event(db, actor, action, summary)` only adds
  a row to the session, so it is saved in the same commit as the change. It's called from `TaskService._log` (every task
  history line), comments, users (including failed logins), projects and the Nutanix sync. The actor's name is copied
  onto the row, so the log stays readable after people are renamed or removed.
- **Assignee suggestions** (`services/suggestion_service.py`): plain scoring from data Kairo already has: similar finished
  task titles (shared keywords), job-title rules (the same `ROUTING` table that routes Nutanix alerts), project
  experience and current load. No AI, so it is instant and explainable.
- **Morning brief** (`services/brief_service.py`): rules build every fact; Ollama, if set up, may only rewrite the
  opening sentence from those facts and is ignored if the answer is empty or rambling.
- **Cluster health** (`InfraService.health`): `PrismClient.list_clusters()` and `count_vms()` (v4 APIs), cached for
  60 seconds in memory; each part fails on its own and the card shows what it could read.
- **Teams** (`integrations/teams.py`): Adaptive Card messages sent in a background thread with an 8-second timeout, so
  a slow or broken webhook never affects a request. Alert cards are sent after the alert's task is committed.

