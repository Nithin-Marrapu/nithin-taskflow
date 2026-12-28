"""
Fill Kairo with a realistic team, projects and tasks for a demo.

Everything goes through the real API (like clicking in the app), so the
dashboard, charts, leaderboard, notifications and history all fill up properly.

Run it while the backend is running:
    cd backend
    .venv\\Scripts\\python.exe scripts\\demo_setup.py                         (Windows, local)
    python scripts/demo_setup.py --url http://172.16.8.33                  (against the VM)

Safe to run twice: people and projects that already exist are skipped, and
tasks are only added to projects this script creates.

Edit PEOPLE below to use your real colleagues' names and emails.
Everyone gets the password in DEMO_PASSWORD; tell them to change it.
"""

import argparse
import json
import sys
from datetime import date, timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# ---------------------------------------------------------------------------
# Settings you can change
# ---------------------------------------------------------------------------
ADMIN_EMAIL = "admin@company.com"
ADMIN_PASSWORD = "Admin@123"
DEMO_PASSWORD = "Welcome@123"  # first-login password for every person below (8+ characters)

# (full name, email, job title). The short key on the left is used in TASKS below.
PEOPLE = {
    "karthik": ("Karthik Rao", "karthik@avancerpi.com", "Cloud Engineer"),
    "ananya": ("Ananya Gupta", "ananya@avancerpi.com", "Automation Engineer"),
    "rahul": ("Rahul Menon", "rahul@avancerpi.com", "Linux Administrator"),
    "divya": ("Divya Nair", "divya@avancerpi.com", "Frontend Developer"),
    "vikram": ("Vikram Singh", "vikram@avancerpi.com", "Backend Developer"),
    "meera": ("Meera Iyer", "meera@avancerpi.com", "QA Engineer"),
}

# (name, description, deadline in days from today)
PROJECTS = [
    ("Nutanix Cluster Upgrade", "Upgrade AOS, AHV and firmware on the production cluster using LCM.", 21),
    ("Self-Service Automation", "Runbooks and blueprints in NCM Self-Service for common VM tasks.", 35),
    ("Linux Server Hardening", "Patch, secure and standardise all Ubuntu and RHEL servers.", 28),
    ("Client Portal Revamp", "New customer portal with ticket tracking and reports.", 45),
]

# (project index, title, priority, person key or None, due in days, final status)
# final status: "todo", "in_progress" or "completed" (completed ones give leaderboard points).
TASKS = [
    # Nutanix Cluster Upgrade
    (0, "Run LCM inventory on production cluster", "high", "karthik", 2, "completed"),
    (0, "Take snapshots of critical VMs before upgrade", "high", "karthik", 3, "completed"),
    (0, "Upgrade AOS to latest LTS", "high", "karthik", 6, "in_progress"),
    (0, "Upgrade AHV hypervisor", "medium", "rahul", 9, "todo"),
    (0, "Firmware upgrade on all nodes", "medium", "rahul", 12, "todo"),
    (0, "Post-upgrade health check with NCC", "high", "meera", 14, "todo"),
    # Self-Service Automation
    (1, "Runbook: list and check VM by name", "high", "ananya", 1, "completed"),
    (1, "Runbook: power on / off VMs in a category", "medium", "ananya", 5, "in_progress"),
    (1, "Blueprint: Ubuntu VM with nginx", "medium", "ananya", 10, "todo"),
    (1, "Add approval policy for VM creation", "low", None, 18, "todo"),
    (1, "Document runbooks for the support team", "low", "meera", 20, "todo"),
    # Linux Server Hardening
    (2, "Inventory all servers into servers.txt", "medium", "rahul", 1, "completed"),
    (2, "Disable SSH password login, keys only", "high", "rahul", 4, "in_progress"),
    (2, "Apply security patches with apt", "high", "rahul", 3, "completed"),
    (2, "Set up rsync backups of /etc and /home", "medium", "karthik", 8, "todo"),
    (2, "Configure ufw firewall rules", "medium", None, 11, "todo"),
    # Client Portal Revamp
    (3, "Design new login and dashboard screens", "high", "divya", 2, "completed"),
    (3, "Build ticket API endpoints", "high", "vikram", 6, "in_progress"),
    (3, "Ticket list page with filters", "medium", "divya", 9, "in_progress"),
    (3, "Email notifications for ticket updates", "medium", "vikram", 15, "todo"),
    (3, "End-to-end test of ticket flow", "high", "meera", 12, "todo"),
    (3, "Export tickets to CSV", "low", "vikram", 25, "todo"),
]

# (task title, who writes it: person key or "admin", text). @first-name mentions notify people.
COMMENTS = [
    ("Upgrade AOS to latest LTS", "admin", "@karthik please share the maintenance window before you start."),
    ("Upgrade AOS to latest LTS", "karthik", "Planned for Saturday 10 PM, snapshots are done. @admin ok?"),
    ("Build ticket API endpoints", "vikram", "@divya the list endpoint is ready, you can connect the page."),
    ("Disable SSH password login, keys only", "rahul", "Keys copied to all servers, switching off passwords tonight."),
    ("Runbook: power on / off VMs in a category", "admin", "@ananya great work on the first runbook, same style here."),
]


# ---------------------------------------------------------------------------
# Small HTTP helpers (standard library only, nothing to install)
# ---------------------------------------------------------------------------
class Api:
    """A tiny client for the Kairo API."""

    def __init__(self, base_url: str) -> None:
        """Remember the server address, e.g. http://localhost:8000."""
        self.base_url = base_url.rstrip("/")

    def call(self, method: str, path: str, token: str | None = None, body: dict | None = None):
        """Send one JSON request. Returns (status code, parsed JSON or None)."""
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = json.dumps(body).encode() if body is not None else None
        request = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except HTTPError as error:
            raw = error.read()
            return error.code, json.loads(raw) if raw else None

    def login(self, email: str, password: str) -> str:
        """Log in and return the JWT. Stops the script if the login fails."""
        form = urlencode({"username": email, "password": password}).encode()
        request = Request(f"{self.base_url}/api/auth/login", data=form, method="POST")
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read())["access_token"]
        except HTTPError as error:
            sys.exit(f"Login failed for {email} ({error.code}). Check the email/password at the top of this file.")


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------
def create_people(api: Api, admin_token: str) -> dict[str, dict]:
    """Add every person in PEOPLE (or find them if they already exist). Returns key → user."""
    _, existing = api.call("GET", "/api/users", admin_token)
    by_email = {user["email"].lower(): user for user in existing}
    people = {}
    for key, (name, email, title) in PEOPLE.items():
        if email.lower() in by_email:
            people[key] = by_email[email.lower()]
            print(f"  = {name} already exists")
            continue
        status, user = api.call(
            "POST",
            "/api/users",
            admin_token,
            {"full_name": name, "email": email, "password": DEMO_PASSWORD, "role": "employee", "job_title": title},
        )
        if status != 201:
            sys.exit(f"Could not add {name}: {user}")
        people[key] = user
        print(f"  + {name} ({title})")
    return people


def create_projects(api: Api, admin_token: str) -> dict[int, dict]:
    """Create the demo projects. Returns index → project, only for projects created now."""
    created = {}
    for index, (name, description, deadline_days) in enumerate(PROJECTS):
        deadline = (date.today() + timedelta(days=deadline_days)).isoformat()
        status, project = api.call(
            "POST", "/api/projects", admin_token, {"name": name, "description": description, "deadline": deadline}
        )
        if status == 409:
            print(f"  = {name} already exists (its tasks are left as they are)")
            continue
        if status != 201:
            sys.exit(f"Could not create project {name}: {project}")
        created[index] = project
        print(f"  + {name}")
    return created


def create_tasks(api: Api, admin_token: str, projects: dict[int, dict], people: dict[str, dict]) -> dict[str, dict]:
    """Create and assign the demo tasks in the new projects. Returns title → task."""
    tasks = {}
    for project_index, title, priority, person, due_days, _final in TASKS:
        if project_index not in projects:
            continue  # project existed before: don't add duplicate tasks
        body = {
            "title": title,
            "priority": priority,
            "due_date": (date.today() + timedelta(days=due_days)).isoformat(),
            "assignee_id": people[person]["id"] if person else None,
        }
        status, task = api.call("POST", f"/api/projects/{projects[project_index]['id']}/tasks", admin_token, body)
        if status != 201:
            sys.exit(f"Could not create task {title}: {task}")
        tasks[title] = task
    print(f"  + {len(tasks)} tasks created and assigned")
    return tasks


def move_tasks_like_the_team(api: Api, tasks: dict[str, dict], people: dict[str, dict]) -> None:
    """Each person logs in and moves their own tasks forward (this fills the leaderboard and notifications)."""
    tokens = {}
    moved = 0
    for _project, title, _priority, person, _due, final_status in TASKS:
        if title not in tasks or person is None or final_status == "todo":
            continue
        if person not in tokens:
            tokens[person] = api.login(people[person]["email"], DEMO_PASSWORD)
        steps = ["in_progress"] if final_status == "in_progress" else ["in_progress", "completed"]
        for step in steps:  # move through the columns like a real person would
            api.call("PATCH", f"/api/tasks/{tasks[title]['id']}", tokens[person], {"status": step})
        moved += 1
    print(f"  + {moved} tasks moved forward by their owners")


def add_comments(api: Api, admin_token: str, tasks: dict[str, dict], people: dict[str, dict]) -> None:
    """Post the demo comments (with @mentions, which create notifications)."""
    added = 0
    for title, author, text in COMMENTS:
        if title not in tasks:
            continue
        token = admin_token if author == "admin" else api.login(people[author]["email"], DEMO_PASSWORD)
        status, _ = api.call("POST", f"/api/tasks/{tasks[title]['id']}/comments", token, {"body": text})
        added += status == 201
    print(f"  + {added} comments with @mentions")


def sync_nutanix_alerts(api: Api, admin_token: str) -> None:
    """Pull Nutanix alerts (sample alerts in demo mode) so the Nutanix Ops page has data."""
    status, result = api.call("POST", "/api/infra/sync", admin_token)
    if status == 200:
        print(
            f"  + {result['created']} Nutanix alerts turned into tasks"
            + (f" ({result['error']})" if result["error"] else "")
        )
    else:
        print("  - Nutanix sync skipped (this server version has no /api/infra)")


def main() -> None:
    """Run every step in order and print a short summary."""
    parser = argparse.ArgumentParser(description="Fill Kairo with demo data through the API.")
    parser.add_argument("--url", default="http://localhost:8000", help="Backend address (default: local)")
    url = parser.parse_args().url

    api = Api(url)
    print(f"Connecting to {url} ...")
    admin_token = api.login(ADMIN_EMAIL, ADMIN_PASSWORD)

    print("People:")
    people = create_people(api, admin_token)
    print("Projects:")
    projects = create_projects(api, admin_token)
    print("Tasks:")
    tasks = create_tasks(api, admin_token, projects, people)
    move_tasks_like_the_team(api, tasks, people)
    add_comments(api, admin_token, tasks, people)
    print("Nutanix Ops:")
    sync_nutanix_alerts(api, admin_token)

    print("\nDone. Log in as any person with password", DEMO_PASSWORD)
    for name, email, _title in PEOPLE.values():
        print(f"  {email:28} {name}")


if __name__ == "__main__":
    main()
