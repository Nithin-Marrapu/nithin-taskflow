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

Rules are enforced in the services. The frontend hides buttons for convenience only.

### Business rules checked
- Tasks can only be assigned to **active employees** (not admins, not deactivated users).
- New tasks can't have a due date in the past.
- Project names and user emails are unique, ignoring upper/lower case.
- Admins can't deactivate or demote their own account (prevents locking everyone out).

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
