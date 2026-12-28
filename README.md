# Kairo — Project & Task Management

*The right task at the right time.* (Codebase and repository name: `taskflow`.)

![CI](https://github.com/Nithin-Marrapu/nithin-taskflow/actions/workflows/ci.yml/badge.svg)
![Tests](https://img.shields.io/badge/tests-84%20passing-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-96%25-brightgreen)
![Code style](https://img.shields.io/badge/code%20style-ruff-261230)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Databases](https://img.shields.io/badge/db-PostgreSQL%20%7C%20MySQL%20%7C%20SQLite-336791)

A small internal tool for organising projects and tracking the tasks inside them.
Admins create projects, break them into tasks and **assign each task to an employee**.
Employees log in to their own panel, see only their work and update its status.

![Admin dashboard](docs/screenshots/02-admin-dashboard.png)

---

## Contents
1. [Features](#features)
2. [Tech stack and why](#tech-stack-and-why)
3. [Quick start with Docker](#quick-start-with-docker)
4. [Local development](#local-development)
5. [Running the tests](#running-the-tests)
6. [Project structure](#project-structure)
7. [Database design](#database-design)
8. [API](#api)
9. [Screenshots](#screenshots)
10. [Deployment, Git and CI](#deployment-git-and-ci)
11. [Design decisions](#design-decisions)

More detail: [Architecture](docs/ARCHITECTURE.md) · [API reference](docs/API.md) · [Deploying to a VM](docs/DEPLOYMENT.md)

---

## Features

### Required by the brief
| Area | What you can do |
|---|---|
| **Projects** | Create, list, open (details + tasks), update and delete projects |
| **Tasks** | Create tasks in a project, assign them to an employee, edit them, move them between **Todo → In Progress → Completed** |
| **Search & filters** | Filter by status or employee, search title/description, sort by creation date or priority |
| **Dashboard** | Total projects and tasks; completed, in-progress and pending counts; how tasks are spread across employees |

### Extra mile
| Feature | Why it matters |
|---|---|
| **Kairo Assistant 🤖** | A chat panel on every page (**✨ Ask Kairo** or Ctrl+K): "What's due this week?", "What should I work on next?", "Summarize Client Portal", "Mark Upgrade AOS as done", "Create a task to verify backups for Karthik, Friday". It answers from real data with clickable task cards, and suggests changes as **Confirm** cards: nothing changes until you click. Uses Ollama's tool calling when available, built-in rules otherwise |
| **Nutanix integration 🖥️** | Kairo connects to **Prism Central**: every open alert becomes a task, routed to the right engineer by job title (storage/VM → Cloud, host/CVM → Linux, upgrades/LCM → Cloud) and to whoever is least busy, with priority and due date from the severity. When Prism marks the alert resolved, the task closes itself. From any alert task you can **run a Calm/Self-Service runbook** (e.g. `NM_ListandCheck_VM`) and the result is posted as a comment. Admins get a **Nutanix Ops** page; the assistant answers "Any cluster issues today?". Works in **demo mode** with sample data until `PRISM_URL` is set |
| **Cluster health card 🖥️** | The admin dashboard and Nutanix Ops show every cluster from Prism Central with its AOS version, node count and status (red = a critical alert, orange = other alerts, green = healthy), plus VM totals. Prism is asked at most once a minute, and if one part can't be read the rest still shows |
| **Morning brief ☀️** | One click writes today's standup: admins get critical alerts, overdue and due-today tasks, what got done in the last 24 hours, who is overloaded or has room, and projects at risk; employees get their own day and what to start next. Copy it, or send it to Teams. Ollama (if set up) only rewrites the opening line from the same facts |
| **Smart assignee suggestions ✨** | While typing a task title, Kairo suggests the best three people and says why: similar tasks they finished, a matching job title, knowing the project, and how busy they are. One click assigns |
| **Activity log 🕑** | A company-wide audit trail: every login (and failed login), person, project, task, comment and Nutanix event, saved in the same database commit as the change. Filter by area, person, words and dates; lines about a task open it |
| **Microsoft Teams 💬** | With `TEAMS_WEBHOOK_URL` set, new Nutanix alerts (warning and worse by default) are posted to a channel as cards with who owns them and an "Open in Kairo" button; the morning brief can be sent there too. Sending happens in the background, so Teams being slow never slows Kairo |
| **Live updates ⚡** | A WebSocket (`/api/ws`) pushes changes to every open browser: when an admin assigns a task it appears on the employee's board instantly, no refresh. A green "Live" dot shows the connection, which reconnects by itself |
| **Notifications 🔔** | Bell with unread count: task assigned to you, employee moved a task (for admins), comments, @mentions, due today/tomorrow and overdue reminders. Click one to open its task; "Mark all read" |
| **Comments with @mentions 💬** | A discussion thread on every task. `@ravi` notifies Ravi (only people who can open the task), and comments appear live for everyone viewing it |
| **AI helper ✨** | Type "Fix login bug, high priority, Ravi, due Friday" and get a filled-in task form to confirm. Projects get a written AI status summary. Works offline with built-in rules, or uses a local LLM through [Ollama](https://ollama.com) when `OLLAMA_URL` is set, falling back to the rules if it's unavailable |
| **Charts 📈** | Dashboard: tasks created vs. completed per week. Project page: burndown chart with an "ideal pace to deadline" line. Plain SVG, no chart library |
| **Calendar view 📅** | Every task on its due date, by month, coloured by priority, overdue in red |
| **Export 📤** | Tasks (with the current filters) and the leaderboard download as CSV for Excel; dashboard and leaderboard have a print-friendly "Print / PDF" view. CSV cells are made formula-safe |
| **Dark mode 🌙** | One click in the top bar; remembered per browser, follows the computer's setting by default |
| **Look and feel 🎨** | Clean, Mobbin-inspired design: white page, near-black text and pill buttons, one warm red-to-orange accent. All colours are CSS variables at the top of `styles.css`. The **🎄 button** switches on an optional festive (Christmas) look with snow; it's off by default and remembered per browser |
| **Two fully separate panels with JWT login** | Admin panel at `/admin/...` and Employee panel at `/employee/...`, each with its own menu and colour. An employee who opens an admin URL gets an "Access denied" page, and the API refuses them with 403 even with a valid token |
| **Team leaderboard 🏆** | Points for completed tasks (high 3, medium 2, low 1, +1 if on time), a gold/silver/bronze podium, badges (Top performer, Always on time, High-priority hero), and week/month/all-time views. Both panels can see it |
| **Kanban board for employees** | "My Board" lets employees drag a task from To Do → In Progress → Completed. The card moves instantly and is saved to the server; if saving fails it moves back |
| **Database migrations (Alembic)** | Schema changes are versioned scripts applied automatically on start-up, so the database can change safely without losing data |
| **Code-quality checks** | `ruff` lint and formatting, plus a 90% minimum test coverage (currently 95%), enforced in CI |
| **Employee management** | Admins add people, edit them, and deactivate them (history is kept, login is blocked) |
| **Task history (audit trail)** | Every create, assignment and status change is recorded: who, what, when |
| **Overdue tracking** | Due dates, an overdue flag, an overdue filter and an overdue count on the dashboard |
| **Project progress** | Each project shows task counts and a % complete bar |
| **Priority filter, due-date sort, pagination** | Lists stay usable as data grows |
| **Runs on PostgreSQL, MySQL or SQLite** | Same code; only `DATABASE_URL` changes |
| **Docker** | One command starts database, API and web app |
| **GitHub Actions CI** | Lint, tests on SQLite, PostgreSQL and MySQL with coverage, frontend build and Docker build on every push |
| **Auto-deploy to a VM from Git** | Optional `git push` → VM rebuilds and restarts the app ([guide](docs/DEPLOYMENT.md)) |
| **120 automated tests** | Main flows, edge cases, permission rules, live updates and the AI parser |

---

## Tech stack and why

| Area | Choice | Why |
|---|---|---|
| Language | **Python 3.12** | Preferred in the brief; readable and quick to build with |
| Backend | **FastAPI** | Validates input with type hints and generates interactive API docs automatically |
| ORM | **SQLAlchemy 2** | Clear models and relationships; one codebase works on PostgreSQL, MySQL and SQLite |
| Validation | **Pydantic 2** | Rejects bad input (empty titles, invalid statuses, past due dates) before it reaches the database |
| Database | **PostgreSQL 16** (MySQL 8 supported) | Reliable, strict constraints, standard in production |
| Auth | **JWT + bcrypt** | Stateless login tokens; passwords stored only as salted hashes |
| Frontend | **React 18 + Vite** | Component-based UI, fast dev server, small production build |
| Testing | **Pytest** | Simple tests with fixtures; a fresh database for every test |
| Delivery | **Docker Compose, nginx, GitHub Actions** | Same setup on a laptop, in CI and on a VM |

---

## Quick start with Docker

Needs only Docker and Docker Compose.

```bash
git clone <your-repo-url> taskflow
cd taskflow
cp .env.example .env          # then edit the passwords and JWT secret
docker compose up -d --build
```

Open **http://localhost**. API docs are at **http://localhost/docs**.

| Account | Email | Password |
|---|---|---|
| Admin | `admin@company.com` | `Admin@123` |
| Employee (demo data) | `ravi@company.com` | `Employee@123` |

The admin comes from `FIRST_ADMIN_*` in `.env`. Demo employees, projects and tasks load when
`SEED_DEMO_DATA=true` and the database has no projects yet.

**Use MySQL instead of PostgreSQL:**

```bash
docker compose -f docker-compose.mysql.yml up -d --build
```

**Stop:** `docker compose down` (data is kept). **Wipe all data:** `docker compose down -v`.

---

## Local development

Run the API and the web app separately, with live reload. No database server needed: SQLite is the default.

**Backend** (terminal 1):
```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
SEED_DEMO_DATA=true uvicorn app.main:app --reload
```
API: http://localhost:8000 · Docs: http://localhost:8000/docs

**Frontend** (terminal 2):
```bash
cd frontend
npm install
npm run dev
```
Web app: http://localhost:5173 (requests to `/api` are forwarded to port 8000).

To use PostgreSQL locally, set `DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/taskflow`.

---

## Running the tests

```bash
cd backend
pytest -v
```

Every test gets a brand-new empty database, so tests never depend on each other.
To run the same tests against PostgreSQL or MySQL:

```bash
TEST_DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/taskflow_test pytest
```

With a coverage report, and the code-quality checks CI runs:

```bash
pytest --cov                # shows which lines the tests exercise (currently 96%)
ruff check .                # lint: catches bugs and bad patterns
ruff format --check .       # formatting: consistent style
```

**What is covered (84 tests):**
- **Auth:** login, wrong password, unknown email (same error), deactivated user, missing or bad token
- **Projects:** CRUD, duplicate names, **a project with no tasks**, progress maths, delete cascades to tasks, employee visibility
- **Tasks:** create and assign, invalid input (empty title, bad status/priority, past due date, bad date format), assigning to unknown, inactive or admin users, filters, search, sorting (priority in real order, not alphabetical), pagination, overdue logic
- **Permissions:** every admin endpoint returns 403 for employees; forged, expired and role-tampered JWTs are refused; deactivated users' tokens stop working at once; employees can't edit fields other than status or see other people's tasks
- **Dashboard:** empty database (no division by zero), counts, per-employee workload, employee-only view
- **History:** activity log records each change in order
- **Leaderboard:** points per priority, on-time bonus, late tasks get no bonus, period filter, shared ranks for ties, badges, deactivated users excluded
- **Migrations:** they build every table, match the models exactly (CI fails if a migration is forgotten), and are safe to run twice

A Postman-style manual check is also possible through the Swagger UI at `/docs` (click **Authorize**, log in, try any endpoint).

---

## Project structure

```
taskflow/
├── backend/
│   ├── app/
│   │   ├── main.py              # creates the app, start-up tasks
│   │   ├── seed.py              # optional demo data
│   │   ├── core/                # settings, database, security, errors
│   │   ├── models/              # database tables (SQLAlchemy)
│   │   ├── schemas/             # request/response shapes (Pydantic)
│   │   ├── services/            # business logic, one class per area
│   │   └── api/                 # HTTP routes + auth dependencies
│   ├── migrations/              # Alembic database migrations
│   ├── tests/                   # pytest suite
│   ├── alembic.ini
│   ├── pyproject.toml           # ruff and coverage settings
│   ├── Dockerfile
│   └── requirements*.txt
├── frontend/
│   ├── src/
│   │   ├── api/                 # one function per API endpoint
│   │   ├── context/             # logged-in user (AuthContext)
│   │   ├── components/          # layout, task table, forms, badges
│   │   ├── pages/               # dashboard, board, projects, tasks, employees, login
│   │   └── styles.css
│   ├── nginx.conf               # serves the app, forwards /api to the backend
│   └── Dockerfile
├── docs/                        # architecture, API, deployment, screenshots, openapi.json
├── deploy/post-receive          # optional Git hook for auto-deploy on a VM
├── docker-compose.yml           # PostgreSQL stack
├── docker-compose.mysql.yml     # MySQL stack
├── .github/workflows/ci.yml     # CI pipeline
└── Makefile                     # shortcuts: make up, make test, ...
```

**Request flow in the backend (layers):**

```mermaid
flowchart LR
    A[Browser / React] -->|HTTP + JWT| B[Route<br/>api/routes]
    B -->|validated schema| C[Service<br/>services/]
    C -->|SQLAlchemy| D[(Database)]
    B -.->|Depends| E[Auth check<br/>api/deps.py]
```

Routes only handle HTTP. Services hold the rules (who can do what, what counts as valid).
Models describe the tables. This split keeps each file small and makes the rules easy to test.

---

## Database design

```mermaid
erDiagram
    USERS ||--o{ TASKS : "is assigned"
    USERS ||--o{ PROJECTS : creates
    PROJECTS ||--o{ TASKS : contains
    TASKS ||--o{ TASK_ACTIVITIES : "has history"
    USERS ||--o{ TASK_ACTIVITIES : performs

    USERS {
        int id PK
        string full_name
        string email UK
        string hashed_password
        string role "admin | employee"
        string job_title
        bool is_active
    }
    PROJECTS {
        int id PK
        string name UK
        text description
        string status "active | on_hold | completed"
        date deadline
        int created_by_id FK
    }
    TASKS {
        int id PK
        int project_id FK "ON DELETE CASCADE"
        string title "CHECK not empty"
        text description
        string status "todo | in_progress | completed"
        string priority "low | medium | high"
        int assignee_id FK "ON DELETE SET NULL"
        date due_date
        datetime completed_at
    }
    TASK_ACTIVITIES {
        int id PK
        int task_id FK "ON DELETE CASCADE"
        int actor_id FK
        string action
        string message
    }
```

Key rules enforced by the database itself: unique emails and project names, a task must belong to a
project, deleting a project deletes its tasks, and removing a user un-assigns their tasks instead of
deleting them. Indexes cover the common filters (project, status, assignee). Full details in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

### Changing the database (migrations)

Tables are created and updated by **Alembic migrations**, not by hand. On start-up the app applies any
new migration automatically. To add a column, for example `estimated_hours` on tasks:

```bash
cd backend
# 1. Add the column to the model in app/models/task.py
# 2. Let Alembic write the migration by comparing the models with the database
alembic revision --autogenerate -m "add estimated hours to tasks"
# 3. Review the new file in migrations/versions/, then apply it
alembic upgrade head
```

`alembic downgrade -1` undoes the last migration. A test checks the models and migrations always match.

---

## API

Interactive docs are generated automatically: **`/docs`** (Swagger) and **`/redoc`**.
The OpenAPI file is saved at [docs/openapi.json](docs/openapi.json) and can be imported into Postman.

| Method | Endpoint | Who | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | anyone | Log in, get a JWT |
| GET | `/api/auth/me` | logged in | Current user |
| GET / POST | `/api/users` | admin | List / add employees |
| PATCH / DELETE | `/api/users/{id}` | admin | Edit / deactivate |
| GET / POST | `/api/projects` | all / admin | List / create projects |
| GET / PATCH / DELETE | `/api/projects/{id}` | all / admin | View / edit / delete |
| GET / POST | `/api/projects/{id}/tasks` | all / admin | Project's tasks / create a task |
| GET | `/api/tasks` | logged in | Search, filter, sort tasks (employees: only theirs) |
| GET / PATCH / DELETE | `/api/tasks/{id}` | all / all* / admin | View / update / delete (*employees: status only) |
| GET | `/api/tasks/{id}/activity` | logged in | Task history |
| GET / POST | `/api/tasks/{id}/comments` | logged in | Read / add comments (@mentions notify people) |
| GET | `/api/tasks/export.csv` | logged in | Tasks matching the filters, as CSV |
| GET | `/api/dashboard` | logged in | Summary numbers |
| GET | `/api/dashboard/trends?weeks=8` | logged in | Tasks created vs. completed per week |
| GET | `/api/projects/{id}/burndown?days=30` | logged in | Burndown chart data with ideal line |
| GET | `/api/leaderboard?period=week\|month\|all` | logged in | Ranked points, badges |
| GET | `/api/leaderboard/export.csv` | logged in | Leaderboard as CSV |
| GET | `/api/notifications` | logged in | Your notifications + unread count |
| POST | `/api/notifications/{id}/read`, `/read-all` | logged in | Mark read |
| POST | `/api/assistant/chat` | logged in | Kairo Assistant: answer + task cards + suggested actions |
| GET | `/api/infra/status` | admin | Nutanix mode (demo/live), counts, last sync |
| GET | `/api/infra/alerts` | admin | Alerts and the tasks made from them |
| POST | `/api/infra/sync` | admin | Pull alerts from Prism Central now |
| POST | `/api/infra/demo/alert` | admin | Demo mode only: raise one sample alert |
| POST | `/api/infra/alerts/{id}/resolve` | admin | Mark an alert resolved (closes its task) |
| GET | `/api/infra/runbooks` | logged in | Runbooks you can run |
| POST | `/api/infra/tasks/{id}/runbook` | admin or assignee | Run a runbook for a task; result posted as a comment |
| GET | `/api/infra/health` | admin | Cluster health card: clusters, AOS version, nodes, VM totals, open alerts |
| GET | `/api/brief` | logged in | Morning brief (team view for admins, personal for employees) |
| POST | `/api/brief/teams` | admin | Post the team brief to Teams |
| GET | `/api/users/suggest-assignee?title=…&project_id=…` | admin | Top 3 people for a task, with reasons |
| GET | `/api/audit` | admin | Audit log with filters: `category`, `actor_id`, `search`, `date_from`, `date_to` |
| GET | `/api/teams/status` · POST `/api/teams/test` | admin | Teams connection status / send a test card |
| POST | `/api/ai/task-draft` | admin | Sentence → filled-in task (not saved) |
| GET | `/api/ai/projects/{id}/summary` | logged in | Written project status update |
| WS | `/api/ws?token=<JWT>` | logged in | Live updates (task_changed, comment, notification) |
| GET | `/api/health` | anyone | Health check |

Example: high-priority tasks for employee 3 containing "login", newest first:
```
GET /api/tasks?assignee_id=3&priority=high&search=login&sort_by=created_at&order=desc
```
Full reference with examples: [docs/API.md](docs/API.md).

---

## Screenshots

| Admin | Employee |
|---|---|
| ![Projects](docs/screenshots/03-projects.png) | ![Employee board](docs/screenshots/12-employee-board.png) |
| ![Project detail](docs/screenshots/04-project-detail.png) | ![My tasks](docs/screenshots/10-employee-my-tasks.png) |
| ![Assign task](docs/screenshots/05-assign-task.png) | ![Access denied](docs/screenshots/11-employee-access-denied.png) |
| ![Leaderboard](docs/screenshots/13-leaderboard.png) | ![Employee dashboard](docs/screenshots/09-employee-dashboard.png) |
| ![AI quick add](docs/screenshots/14-ai-quick-add.png) | ![Live notifications](docs/screenshots/15-live-notifications.png) |
| ![Weekly chart](docs/screenshots/17-dashboard-chart.png) | ![Comments with @mentions](docs/screenshots/16-comments-mentions.png) |
| ![Burndown, AI summary, dark mode](docs/screenshots/18-burndown-ai-summary-dark.png) | ![Calendar](docs/screenshots/19-calendar.png) |
| ![Nutanix alerts become tasks](docs/screenshots/20-nutanix-ops.png) | ![Run a runbook from a task](docs/screenshots/21-run-runbook.png) |
| ![Assistant: cluster issues](docs/screenshots/22-assistant-cluster.png) | ![Default look](docs/screenshots/23-default-look.png) |
| ![Cluster health](docs/screenshots/24-cluster-health.png) | ![Morning brief](docs/screenshots/25-morning-brief.png) |
| ![Assignee suggestions](docs/screenshots/26-assignee-suggestions.png) | ![Activity log](docs/screenshots/27-activity-log.png) |
| ![Teams on Nutanix Ops](docs/screenshots/28-teams.png) | |

More in [docs/screenshots](docs/screenshots).

---

## Deployment, Git and CI

- **Git:** the history is a series of small commits, each explaining one change.
- **CI:** `.github/workflows/ci.yml` runs on every push: backend tests on SQLite, PostgreSQL and MySQL,
  the frontend build, and the Docker image build.
- **VM hosting:** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers installing Docker on an Ubuntu VM,
  cloning from GitHub or a local Git server, and optional auto-deploy on `git push`.

---

## Design decisions

- **Layered backend (routes → services → models):** each layer has one job, so code is easy to find,
  change and test. Business errors (`NotFoundError`, `PermissionDeniedError`) are raised in services and
  turned into HTTP responses in one place.
- **OOP where it helps:** one service class per area sharing a `BaseService`, a `TimestampMixin` for
  `created_at`/`updated_at`, and a small exception hierarchy. No extra layers beyond that.
- **Role checked from the database on every request:** the JWT only identifies the user; their role is
  read from the database each time, so a tampered token can't grant admin rights and a demotion or
  deactivation takes effect immediately.
- **Permissions in the service layer, not the UI:** hiding a button isn't security. The API itself
  refuses employees editing anything but status, and returns 404 (not 403) for other people's tasks so
  it doesn't reveal they exist.
- **Deactivate, don't delete, people:** task history and reports stay correct after someone leaves.
- **Database does the heavy lifting:** filters, search, sorting and counts run in SQL with grouped
  queries, avoiding the "one query per row" (N+1) problem.
- **Portable schema:** enums are stored as short strings with validation, so the same tables work on
  PostgreSQL, MySQL and SQLite.

**Possible next steps:** comments on tasks, email notifications for
new assignments, file attachments, and refresh tokens.
