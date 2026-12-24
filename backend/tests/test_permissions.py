"""
Admin panel protection tests.

The frontend shows employees an "Access denied" page for /admin URLs, but the
real protection is here in the API: every admin endpoint must refuse an
employee, even one holding a valid JWT, and even if the token is tampered with.
"""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import get_settings
from tests.conftest import login

# Every endpoint that only admins may use: (HTTP method, URL, JSON body).
# "{project}", "{task}" and "{user}" are replaced with real ids in the test.
ADMIN_ONLY_ENDPOINTS = [
    ("GET", "/api/users", None),
    ("POST", "/api/users", {"full_name": "New Person", "email": "new@company.com", "password": "Secret@123"}),
    ("GET", "/api/users/{user}", None),
    ("PATCH", "/api/users/{user}", {"job_title": "Hacker"}),
    ("DELETE", "/api/users/{user}", None),
    ("POST", "/api/projects", {"name": "Sneaky project"}),
    ("PATCH", "/api/projects/{project}", {"name": "Renamed"}),
    ("DELETE", "/api/projects/{project}", None),
    ("POST", "/api/projects/{project}/tasks", {"title": "Sneaky task"}),
    ("DELETE", "/api/tasks/{task}", None),
]


@pytest.mark.parametrize("method,url,body", ADMIN_ONLY_ENDPOINTS)
def test_employee_is_blocked_from_every_admin_endpoint(
    client, project, make_task, employee, other_employee, method, url, body
):
    """An employee with a perfectly valid login still gets 403 on admin endpoints."""
    task = make_task(project["id"], assignee_id=employee.id)  # even their OWN task can't be deleted
    url = url.format(project=project["id"], task=task["id"], user=other_employee.id)

    response = client.request(method, url, json=body, headers=login(client, employee))

    assert response.status_code == 403, f"{method} {url} should be admin-only"
    assert response.json()["detail"] == "Only admins can do this"


def test_admin_endpoints_need_a_token_at_all(client):
    """No token → 401 (not logged in), before any role check happens."""
    assert client.get("/api/users").status_code == 401
    assert client.post("/api/projects", json={"name": "X project"}).status_code == 401


def test_forged_token_is_rejected(client, employee):
    """A token signed with a different secret (e.g. made up by an attacker) is refused."""
    fake = jwt.encode(
        {"sub": str(employee.id), "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "attacker-guessed-secret-key-that-is-long-enough",
        algorithm="HS256",
    )
    response = client.get("/api/users", headers={"Authorization": f"Bearer {fake}"})
    assert response.status_code == 401


def test_role_comes_from_database_not_from_token(client, employee):
    """
    Even a correctly signed token that *claims* role=admin doesn't make an
    employee an admin: the API looks up the user's real role in the database.
    So promoting or demoting someone takes effect immediately.
    """
    settings = get_settings()
    token = jwt.encode(
        {"sub": str(employee.id), "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get("/api/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_expired_token_is_rejected(client, employee):
    """Tokens stop working after they expire; the user must log in again."""
    settings = get_settings()
    expired = jwt.encode(
        {"sub": str(employee.id), "role": "employee", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert "expired" in response.json()["detail"]


def test_deactivated_employee_token_stops_working_immediately(client, admin_headers, employee):
    """If an admin deactivates someone, their existing token is refused on the next request."""
    employee_headers = login(client, employee)
    client.delete(f"/api/users/{employee.id}", headers=admin_headers)

    assert client.get("/api/tasks", headers=employee_headers).status_code == 401
