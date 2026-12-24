"""Employee management tests (admin only)."""

from tests.conftest import PASSWORD

NEW_EMPLOYEE = {"full_name": "Arjun Reddy", "email": "arjun@company.com", "password": "Secret@123"}


def test_admin_can_create_employee(client, admin_headers):
    response = client.post("/api/users", json=NEW_EMPLOYEE, headers=admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "employee"  # default role
    assert body["is_active"] is True


def test_new_employee_can_log_in(client, admin_headers):
    client.post("/api/users", json=NEW_EMPLOYEE, headers=admin_headers)
    response = client.post("/api/auth/login", data={"username": NEW_EMPLOYEE["email"], "password": "Secret@123"})
    assert response.status_code == 200


def test_duplicate_email_is_rejected_ignoring_case(client, admin_headers):
    client.post("/api/users", json=NEW_EMPLOYEE, headers=admin_headers)
    duplicate = {**NEW_EMPLOYEE, "email": "ARJUN@company.com"}

    response = client.post("/api/users", json=duplicate, headers=admin_headers)
    assert response.status_code == 409


def test_invalid_email_and_short_password_are_rejected(client, admin_headers):
    bad = {"full_name": "X Y", "email": "not-an-email", "password": "short"}
    response = client.post("/api/users", json=bad, headers=admin_headers)

    assert response.status_code == 422
    failed_fields = {error["loc"][-1] for error in response.json()["detail"]}
    assert {"email", "password"} <= failed_fields


def test_employee_cannot_manage_users(client, employee_headers):
    assert client.get("/api/users", headers=employee_headers).status_code == 403
    assert client.post("/api/users", json=NEW_EMPLOYEE, headers=employee_headers).status_code == 403


def test_filter_active_employees_for_assignment_dropdown(client, admin_headers, employee, make_user):
    make_user("Left Company", active=False)
    response = client.get("/api/users?role=employee&active_only=true", headers=admin_headers)

    names = [user["full_name"] for user in response.json()]
    assert names == [employee.full_name]


def test_admin_can_update_employee(client, admin_headers, employee):
    response = client.patch(f"/api/users/{employee.id}", json={"job_title": "Team Lead"}, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["job_title"] == "Team Lead"


def test_deactivate_blocks_login_but_keeps_record(client, admin_headers, employee):
    response = client.delete(f"/api/users/{employee.id}", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    login = client.post("/api/auth/login", data={"username": employee.email, "password": PASSWORD})
    assert login.status_code == 401


def test_admin_cannot_deactivate_themselves(client, admin_headers, admin):
    response = client.delete(f"/api/users/{admin.id}", headers=admin_headers)
    assert response.status_code == 422


def test_unknown_user_returns_404(client, admin_headers):
    assert client.get("/api/users/9999", headers=admin_headers).status_code == 404
