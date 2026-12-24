"""
Demo data: a few employees, projects and tasks, so the app looks alive in a demo.

Runs automatically when SEED_DEMO_DATA=true, and only if there are no projects yet,
so it never duplicates or overwrites real data.

Manual run:  python -m app.seed
"""

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Project, ProjectStatus, Task, TaskActivity, TaskPriority, TaskStatus, User, UserRole
from app.models.base import utcnow
from app.schemas.user import UserCreate
from app.services import UserService

logger = logging.getLogger("taskflow.seed")

DEMO_PASSWORD = "Employee@123"

EMPLOYEES = [
    ("Ravi Kumar", "ravi@company.com", "Backend Developer"),
    ("Priya Sharma", "priya@company.com", "Frontend Developer"),
    ("Arjun Reddy", "arjun@company.com", "DevOps Engineer"),
    ("Sneha Iyer", "sneha@company.com", "QA Engineer"),
]

# (project name, description, status, deadline in days from today)
PROJECTS = [
    ("Customer Portal", "Self-service portal where customers raise and track requests.", ProjectStatus.ACTIVE, 30),
    ("Internal HR App", "Leave requests, payslips and onboarding checklists.", ProjectStatus.ACTIVE, 45),
    ("Cloud Migration", "Move legacy servers to the Nutanix private cloud.", ProjectStatus.ON_HOLD, 90),
]

# (project index, title, priority, status, employee index or None, due in days from today)
TASKS = [
    (0, "Design login page", TaskPriority.HIGH, TaskStatus.COMPLETED, 1, -3),
    (0, "Build ticket API", TaskPriority.HIGH, TaskStatus.IN_PROGRESS, 0, 5),
    (0, "Write API tests", TaskPriority.MEDIUM, TaskStatus.TODO, 3, 10),
    (0, "Set up CI pipeline", TaskPriority.MEDIUM, TaskStatus.COMPLETED, 2, -1),
    (1, "Leave request form", TaskPriority.HIGH, TaskStatus.IN_PROGRESS, 1, 7),
    (1, "Payslip PDF export", TaskPriority.LOW, TaskStatus.TODO, 0, 20),
    (1, "Onboarding checklist", TaskPriority.MEDIUM, TaskStatus.TODO, None, 15),
    (1, "Fix date picker bug", TaskPriority.HIGH, TaskStatus.TODO, 3, -2),  # overdue on purpose
    (2, "Inventory current servers", TaskPriority.MEDIUM, TaskStatus.COMPLETED, 2, -10),
    (2, "Plan VM network layout", TaskPriority.HIGH, TaskStatus.TODO, 2, 25),
    (0, "Customer signup form", TaskPriority.HIGH, TaskStatus.COMPLETED, 1, 3),
    (1, "Holiday calendar page", TaskPriority.MEDIUM, TaskStatus.COMPLETED, 0, 4),
    (0, "Regression test pass", TaskPriority.HIGH, TaskStatus.COMPLETED, 3, 2),
    (2, "Backup old file server", TaskPriority.LOW, TaskStatus.COMPLETED, 2, 6),
]


def seed_demo_data(db: Session) -> None:
    """Insert demo employees, projects and tasks if the database has no projects."""
    if db.scalar(select(Project.id).limit(1)) is not None:
        logger.info("Projects already exist, skipping demo data")
        return

    admin = db.scalar(select(User).where(User.role == UserRole.ADMIN).limit(1))
    users = UserService(db)
    employees = [
        users.get_by_email(email)
        or users.create(UserCreate(full_name=name, email=email, password=DEMO_PASSWORD, job_title=title))
        for name, email, title in EMPLOYEES
    ]

    today = date.today()
    projects = []
    for name, description, status, deadline_days in PROJECTS:
        project = Project(
            name=name,
            description=description,
            status=status,
            deadline=today + timedelta(days=deadline_days),
            created_by_id=admin.id if admin else None,
        )
        db.add(project)
        projects.append(project)
    db.flush()

    for project_index, title, priority, status, employee_index, due_days in TASKS:
        assignee = employees[employee_index] if employee_index is not None else None
        task = Task(
            project_id=projects[project_index].id,
            title=title,
            description=f"{title} for {projects[project_index].name}.",
            priority=priority,
            status=status,
            assignee_id=assignee.id if assignee else None,
            created_by_id=admin.id if admin else None,
            due_date=today + timedelta(days=due_days),
            completed_at=utcnow() if status == TaskStatus.COMPLETED else None,
        )
        db.add(task)
        db.flush()
        db.add(
            TaskActivity(
                task_id=task.id, actor_id=admin.id if admin else None, action="created", message="Created by demo data"
            )
        )

    db.commit()
    logger.info("Demo data loaded: %d employees, %d projects, %d tasks", len(employees), len(projects), len(TASKS))


if __name__ == "__main__":
    from app.core.database import SessionLocal
    from app.main import prepare_database

    prepare_database()
    with SessionLocal() as session:
        seed_demo_data(session)
