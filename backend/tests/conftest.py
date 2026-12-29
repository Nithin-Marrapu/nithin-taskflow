"""
Shared test setup (pytest fixtures).

Each test gets a brand-new, empty database, so tests never affect each other.
By default that's an in-memory SQLite database (fast, nothing to install).
CI also runs the same tests against real PostgreSQL by setting TEST_DATABASE_URL.
"""

import os
from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models import Project, User, UserRole
from app.schemas.user import UserCreate
from app.services import UserService

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite://")

# In-memory SQLite needs one shared connection (StaticPool), or each
# connection would see its own empty database.
if TEST_DATABASE_URL.startswith("sqlite"):
    test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
else:
    test_engine = create_engine(TEST_DATABASE_URL)

TestingSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

PASSWORD = "Password@123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    """A clean database for one test: create all tables, then drop them afterwards."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(autouse=True)
def upload_folder(tmp_path, monkeypatch):
    """Every test stores uploaded files in its own temporary folder."""

    from app.core.config import get_settings

    folder = tmp_path / "uploads"
    monkeypatch.setattr(get_settings(), "upload_dir", str(folder))
    return folder


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    """An HTTP client for the app that uses the test database instead of the real one."""
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)  # not used as a context manager, so the start-up seeding doesn't run
    app.dependency_overrides.clear()


# ------------------------------- People -------------------------------
@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    """Factory: make_user("Ravi", role=UserRole.EMPLOYEE) creates and returns a user."""
    counter = {"n": 0}

    def _make(name: str = "User", role: UserRole = UserRole.EMPLOYEE, active: bool = True) -> User:
        counter["n"] += 1
        email = f"{name.lower().replace(' ', '.')}{counter['n']}@company.com"
        user = UserService(db).create(UserCreate(full_name=name, email=email, password=PASSWORD, role=role))
        if not active:
            user.is_active = False
            db.commit()
        return user

    return _make


@pytest.fixture
def admin(make_user) -> User:
    """A logged-out admin user (log in with the admin_headers fixture)."""
    return make_user("Admin", role=UserRole.ADMIN)


@pytest.fixture
def employee(make_user) -> User:
    """The main employee used in tests."""
    return make_user("Ravi Kumar")


@pytest.fixture
def other_employee(make_user) -> User:
    """A second employee, to check people can't see each other's tasks."""
    return make_user("Priya Sharma")


def login(client: TestClient, user: User) -> dict[str, str]:
    """Log in as a user and return the Authorization header to send with requests."""
    response = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(client, admin) -> dict[str, str]:
    """Authorization header for the admin."""
    return login(client, admin)


@pytest.fixture
def employee_headers(client, employee) -> dict[str, str]:
    """Authorization header for the main employee."""
    return login(client, employee)


# ------------------------------- Data -------------------------------
@pytest.fixture
def project(client, admin_headers) -> dict:
    """One project created through the API."""
    response = client.post("/api/projects", json={"name": "Website Redesign"}, headers=admin_headers)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def make_task(client, admin_headers) -> Callable[..., dict]:
    """Factory: make_task(project_id, title="...", assignee_id=...) creates a task through the API."""

    def _make(project_id: int, **fields) -> dict:
        payload = {"title": "A task", **fields}
        response = client.post(f"/api/projects/{project_id}/tasks", json=payload, headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()

    return _make


@pytest.fixture
def project_in_db(db: Session, admin: User) -> Project:
    """A project inserted directly in the database (for service-level tests)."""
    project = Project(name="Direct Project", created_by_id=admin.id)
    db.add(project)
    db.commit()
    return project
