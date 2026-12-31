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
8. [How the AI assistant works (tool calling)](#how-the-ai-assistant-works-tool-calling)
9. [How the Nutanix Prism integration works](#how-the-nutanix-prism-integration-works)
10. [API](#api)
11. [Screenshots](#screenshots)
12. [Deployment, Git and CI](#deployment-git-and-ci)
13. [Design decisions](#design-decisions)

More detail: [Architecture](docs/ARCHITECTURE.md) · [API reference](docs/API.md) · [Deploying to a VM](docs/DEPLOYMENT.md)

---

## Features

### Required by the brief
| Area | What you can do |
|---|---|
| **Projects** | Create, list, open (details + tasks), update and delete projects |
| **Tasks** | Create tasks in a project, assign them to an employee, edit them, move them between **To Do → In Progress → Review → Completed** |
| **Search & filters** | Filter by status or employee, search title/description, sort by creation date or priority |
| **Dashboard** | Total projects and tasks; completed, in-progress and pending counts; how tasks are spread across employees |

### Product modules (assignment scope, phase 2)
| Module | What you can do |
|---|---|
| **A. Notifications 🔔** | You're told when a task is assigned or reassigned to you (and when it's taken away), when someone else changes your task's status, when an issue is raised, assigned to you, changes status or gets a comment. Unread/read, mark all read, live bell. Everyone only ever sees their own |
| **B. Kanban board ▥** | Four columns: **To Do → In Progress → Review → Completed**. Drag cards between columns *and* up/down inside a column; the order is saved (`tasks.position`). Filter by project, assignee and priority (kept in the URL). Employees only see and move their own cards; the server checks again |
| **C. Project archive 🗄** | Admins archive a project (who and when are recorded) and restore it any time. Archived projects leave the active list, board, All Tasks and dashboard, show in an **Archived** tab, and become read-only: tasks, files and issues are kept but can't be changed |
| **D. Attachments 📎** | Upload PNG, JPG, GIF, WebP or PDF files (up to 10 MB) to a project or a task, preview images and PDFs, download, delete. The type is checked from the file's bytes, files are stored under random names, and the same permissions as the project/task apply |
| **E. Issue tracking 🐞** | Project members raise issues (optionally about a task) with a severity. Lifecycle **Open → In progress → Resolved → Closed**, with reopen; impossible moves are refused. Assignment, discussion, full history, an Issues page and an Issues section on every project |
| **Project members 👥** | Admins add people to a project from its **Members** card (and remove them). Added people get a notification, see the project in their list, and can open its files, add files, and see and raise its issues, even before they have a task. Employees with a task in a project are members automatically. Members still see only their own tasks |

How it was built: each module on its own feature branch, merged into `develop` through a pull request. See [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md).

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
| **Optimistic drag-and-drop** | On the board the card moves instantly and is saved in the background; if the server refuses (e.g. the project was archived meanwhile) it moves back and says why |
| **Database migrations (Alembic)** | Schema changes are versioned scripts applied automatically on start-up, so the database can change safely without losing data |
| **Code-quality checks** | `ruff` lint and formatting, plus a 90% minimum test coverage, enforced in CI |
| **Employee management** | Admins add people, edit them, and deactivate them (history is kept, login is blocked) |
| **Task history (audit trail)** | Every create, assignment and status change is recorded: who, what, when |
| **Overdue tracking** | Due dates, an overdue flag, an overdue filter and an overdue count on the dashboard |
| **Project progress** | Each project shows task counts and a % complete bar |
| **Priority filter, due-date sort, pagination** | Lists stay usable as data grows |
| **Runs on PostgreSQL, MySQL or SQLite** | Same code; only `DATABASE_URL` changes |
| **Docker** | One command starts database, API and web app |
| **GitHub Actions CI** | Lint, tests on SQLite, PostgreSQL and MySQL with coverage, frontend build and Docker build on every push |
| **Auto-deploy to a VM from Git** | Optional `git push` → VM rebuilds and restarts the app ([guide](docs/DEPLOYMENT.md)) |
| **Automated tests** | Main flows, edge cases, permission rules, live updates, the AI parser and assistant, Prism sync, cluster health, Teams, the audit log, and the five product modules (board order, archive rules, file checks, issue lifecycle, notification privacy) |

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
| Migrations | **Alembic** | Versioned schema changes, applied automatically on start-up |
| Live updates | **WebSocket** (FastAPI) | The server pushes changes, so boards update without a refresh |
| AI | **Ollama** (local LLM, e.g. `llama3.2`) | Tool calling on our own machine: company data never leaves the network, no API cost; built-in rules take over when it's off |
| Nutanix | **Prism Central REST API** (v4 alerts/clusters/VMs, v3 runbooks) | Real alerts become tasks; runbooks run from a task |
| Chat alerts | **Microsoft Teams Workflows webhook** | Alert cards go where the team already works; no extra app |
| Delivery | **Docker Compose, nginx, GitHub Actions** | Same setup on a laptop, in CI and on a VM |
| Code quality | **ruff, pytest-cov** | Consistent style and a 90% coverage floor, checked on every push |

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
pytest --cov                # shows which lines the tests exercise (currently 93%, CI needs 90%)
ruff check .                # lint: catches bugs and bad patterns
ruff format --check .       # formatting: consistent style
```

**What is covered (224 test runs):**
- **Auth:** login, wrong password, unknown email (same error), deactivated user, missing or bad token
- **Projects:** CRUD, duplicate names, **a project with no tasks**, progress maths, delete cascades to tasks, employee visibility
- **Tasks:** create and assign, invalid input (empty title, bad status/priority, past due date, bad date format), assigning to unknown, inactive or admin users, filters, search, sorting (priority in real order, not alphabetical), pagination, overdue logic
- **Permissions:** every admin endpoint returns 403 for employees; forged, expired and role-tampered JWTs are refused; deactivated users' tokens stop working at once; employees can't edit fields other than status or see other people's tasks
- **Dashboard:** empty database (no division by zero), counts, per-employee workload, employee-only view
- **History:** activity log records each change in order
- **Leaderboard:** points per priority, on-time bonus, late tasks get no bonus, period filter, shared ranks for ties, badges, deactivated users excluded
- **Kanban:** four columns in order, moves and reordering are saved, drop position must be in the target column, filters, employees can't see or move others' cards, Review counts on the dashboard
- **Archive:** who/when recorded, archived list, restore, read-only rules (no new tasks, edits, moves, comments, deletes), hidden from lists/board/dashboard, Nutanix Ops can't be archived
- **Attachments:** upload/list/download/preview, renamed programs and wrong extensions refused, size limit, path stripping, permissions, uploader-or-admin delete, files removed with their task/project
- **Issues:** raise, full lifecycle with reopen, invalid transitions, who may close/edit/move, assignee must be a member, notifications, filters and counts, employee visibility, archived = read-only
- **Notifications:** assignment, reassignment (old and new assignee), status changes, issues, read/unread, nobody sees or marks someone else's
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
    PROJECTS ||--o{ ATTACHMENTS : "has files"
    TASKS ||--o{ ATTACHMENTS : "has files"
    PROJECTS ||--o{ ISSUES : "has issues"
    TASKS |o--o{ ISSUES : "is about"
    ISSUES ||--o{ ISSUE_COMMENTS : "discussed in"
    ISSUES ||--o{ ISSUE_EVENTS : "has history"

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
deleting them. Indexes cover the common filters (project, status, assignee) and the board order
(`project, status, position`). Phase 2 added `tasks.position`, `projects.archived_at/archived_by_id`,
`attachments`, `issues`, `issue_comments`, `issue_events` and `notifications.issue_id`, each in its own
Alembic migration. Full details in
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

## How the AI assistant works (tool calling)

The assistant does **not** use RAG. Kairo's data is structured (tasks, people, dates, alerts), so the
model is given **tools** that run exact, permission-checked database queries instead of searching text.
Code: `backend/app/services/assistant_service.py`.

### Setup
```
OLLAMA_URL=http://localhost:11434     # empty = rules only, no AI
OLLAMA_MODEL=llama3.2                 # any model trained for tool calling (Llama 3.1/3.2, Qwen 2.5, Mistral)
```

### The tools the model can ask for (`TOOL_SPECS`)
| Tool | What it does |
|---|---|
| `find_tasks` | Search visible tasks: overdue, due within N days, status, keyword, person |
| `next_tasks` | The user's own open tasks in the order to do them |
| `project_summary` | Progress, overdue and upcoming work for one project |
| `team_workload` | Open tasks per person (admins only) |
| `infra_alerts` | Open Nutanix alerts already synced from Prism, with their tasks |
| `propose_task` | Prepare a new task — shown as a **Confirm** card, nothing is saved yet |
| `propose_status` | Prepare a status change — shown as a **Confirm** card |

Each tool is described with a name, a plain-English description and JSON-schema parameters.

### What happens on one question
```
You: "What's overdue?"
1. Kairo → Ollama  POST /api/chat  { system prompt, last 10 messages, tools: TOOL_SPECS }
2. Ollama puts the tool list into the prompt with the model's chat template
3. The model (fine-tuned for function calling) predicts a JSON call:
      {"name": "find_tasks", "arguments": {"overdue": true}}
   Ollama returns it as message.tool_calls
4. Kairo (_run_tool) maps the name to a real Python method, keeps only allowed arguments,
   and runs it on the database AS THE LOGGED-IN USER
5. Kairo sends a short result back as a {"role": "tool"} message and calls Ollama again
6. The model now answers in words: "You have 3 overdue tasks, the oldest is …"
   The UI shows the answer plus the tasks as clickable cards
```
Steps 3–5 repeat at most **4 times** (`MAX_TOOL_ROUNDS`).

### Why it's safe
- **The model never executes anything** and never touches the database — it only names a tool.
- **Unknown tools and extra arguments are ignored**; missing arguments return "needs more information".
- **Permissions:** every tool runs with the user's own role, so employees only see their own work.
- **Changes need a human:** `propose_*` tools only create a Confirm button.
- **Minimal data to the model:** tools return titles, status and dates, at most a few tasks.
- **Fallback:** if Ollama is off, slow (20 s timeout), missing the model or errors, a rule-based engine
  answers the same questions. The feature never breaks.
- **Local:** Ollama runs on our machine, so nothing leaves the network.

### Other AI uses (`ai_service.py`)
Quick-add ("fix storage alert for Faadil tomorrow, high") and project summaries use Ollama's
`/api/generate` (JSON mode). Rules parse the text first; the AI result is merged on top. The morning
brief's facts are always built by rules — Ollama only rewrites the opening line.

---

## How the Nutanix Prism integration works

Kairo talks to Prism Central directly over REST. No AI is involved here. Code:
`backend/app/integrations/prism.py` (API client) and `backend/app/services/infra_service.py` (logic).

### Connection
```
PRISM_URL=https://<prism-central-ip>:9440   # empty = demo mode with sample data
PRISM_USERNAME=<service account>
PRISM_PASSWORD=<password>                   # only in .env, never in Git
PRISM_VERIFY_SSL=false                      # Prism usually has a self-signed certificate
PRISM_SYNC_MINUTES=2                        # 0 = only when "Sync now" is clicked
```
Requests use **HTTP Basic auth** with a 20-second timeout.

### APIs used
| Purpose | Call |
|---|---|
| Open alerts | `GET /api/monitoring/v4.0/serviceability/alerts?$filter=isResolved eq false&$limit=100` |
| Clusters | `GET /api/clustermgmt/v4.0/config/clusters` |
| VM totals | `GET /api/vmm/v4.0/ahv/config/vms?$limit=1` (reads only the total count) |
| List runbooks | `POST /api/nutanix/v3/runbooks/list` |
| Run a runbook | `POST /api/nutanix/v3/runbooks/{id}/execute`, then poll `GET /api/nutanix/v3/runbooks/runlogs/{run_id}` |

Paths are configurable in `.env` for other Prism Central versions.

### Alert → task (the sync)
A background loop in `main.py` runs `InfraService.sync()` every `PRISM_SYNC_MINUTES` (in a worker
thread, so the API stays responsive); **Sync now** runs it on demand.

```
Prism alerts ──► new extId? ──no──► skip (already a task — no duplicates)
                     │yes
     severity → priority + due date   (critical → high, today · warning → medium, 2 days · info → low, 7 days)
     keywords → team → least-busy person
         lcm / upgrade / aos / firmware        → Cloud
         disk / storage / cvm / host / node    → Linux, Cloud
         vm / snapshot / runbook               → Automation, Cloud
                     │
     task in "Nutanix Ops" ─► bell + live board + Teams card + Activity log
                     │
     alert no longer in Prism ─► task resolved automatically, with a comment
```

### Cluster health card
Reads clusters (skipping the Prism Central entry itself) and VM totals, cached for **60 seconds** so
dashboard refreshes don't load Prism. Each part fails on its own: if VMs can't be read, clusters still
show. A cluster is red with a critical alert, orange with others, green when healthy.

### Runbooks
From an alert task, **Run runbook** starts a Self-Service runbook with its variables, polls every
2 seconds until it finishes, then posts the result as a comment and in the Activity log.

### Real or demo — the adapter pattern
`PrismClient` (real) and `DemoPrism` (sample data) have the same methods (`list_alerts`,
`list_clusters`, `count_vms`, `list_runbooks`, `run_runbook`). `get_prism()` picks one based on
`PRISM_URL`, so the rest of the code — and the tests — never care which is in use.

### How the assistant sees alerts
The `infra_alerts` tool reads alerts **already synced into the database** (at most a couple of minutes
old), so chat questions never put load on Prism Central.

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
| GET | `/api/tasks/board?project_id=&assignee_id=&priority=` | logged in | Kanban columns with cards in order (employees: own cards) |
| PATCH | `/api/tasks/{id}/move` | logged in | Drop a card: `{status, before_task_id}` (null = bottom) |
| GET | `/api/projects?archived=true` | logged in | The archived-projects list |
| POST | `/api/projects/{id}/archive` · `/restore` | admin | Archive / restore a project |
| GET / POST | `/api/tasks/{id}/attachments` | logged in | Files on a task / upload one (multipart field `file`) |
| GET / POST | `/api/projects/{id}/attachments` | admin or member | Files on a project / upload one |
| GET | `/api/projects/{id}/members` | admin or member | Everyone who can see the project (`via_task` = member through a task) |
| POST | `/api/projects/{id}/members` | admin | `{"user_id": 5}` adds an employee; they're notified |
| DELETE | `/api/projects/{id}/members/{user_id}` | admin | Remove someone who was added |
| GET | `/api/attachments/{id}/download?inline=true` | logged in | The file (inline = preview images and PDFs) |
| DELETE | `/api/attachments/{id}` | uploader or admin | Delete a file |
| GET | `/api/issues?status=&severity=&assignee_id=&search=&open_only=` | logged in | Issues you can see, with per-status counts |
| GET / POST | `/api/projects/{id}/issues` | members | A project's issues / raise one |
| GET / PATCH / DELETE | `/api/issues/{id}` | members / reporter or admin / admin | View / edit or assign / delete |
| POST | `/api/issues/{id}/status` | reporter, assignee, admin | `{status, note}`: start, resolve, close, reopen |
| GET / POST | `/api/issues/{id}/comments` · GET `/api/issues/{id}/history` | members | Discussion / history |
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
| ![Teams on Nutanix Ops](docs/screenshots/28-teams.png) | ![Kanban board with Review](docs/screenshots/29-kanban-board.png) |
| ![Archived projects](docs/screenshots/30-archived-projects.png) | ![Attachment preview](docs/screenshots/31-attachment-preview.png) |
| ![Issue detail](docs/screenshots/32-issue-detail.png) | ![Issues list](docs/screenshots/33-issues-list.png) |

More in [docs/screenshots](docs/screenshots).

---

## Deployment, Git and CI

- **Git:** `main` is what runs in production, `develop` collects finished work, and every module is
  built on a `feature/<name>` branch with small commits and merged into `develop` through a pull request
  (template in `.github/pull_request_template.md`). The full workflow, including resolving conflicts,
  reverting and cherry-picking, is in [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md).
- **CI:** `.github/workflows/ci.yml` runs on every push to `main`/`develop` and every pull request:
  backend tests on SQLite, PostgreSQL and MySQL, the frontend build, and the Docker image build.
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
- **Board order by neighbour, not by index:** a drop sends "put it above card X". That stays correct
  when the board is filtered, and the server renumbers the column so positions never drift.
- **Archive = read-only, not hidden data:** archiving keeps every task, file and issue and only blocks
  changes (409 with "restore it to make changes"), so nothing is lost and restoring is instant.
- **Files are checked by content:** the first bytes decide the type, the name's extension must match,
  and files get random storage names, so a renamed program or a `../` path can't get through.
  Storage sits behind a small class, so it can move to object storage (Nutanix Objects, S3) later.
- **Issue lifecycle in one table:** `ISSUE_TRANSITIONS` lists which status may follow which; the API
  returns `allowed_next` per user, so the UI only shows buttons that will work.
- **Database does the heavy lifting:** filters, search, sorting and counts run in SQL with grouped
  queries, avoiding the "one query per row" (N+1) problem.
- **Portable schema:** enums are stored as short strings with validation, so the same tables work on
  PostgreSQL, MySQL and SQLite.

**Possible next steps:** auto-escalation when an alert task stays open too long, SSO login,
RAG search over runbooks and Nutanix KB articles, email notifications, file attachments, and refresh tokens.
