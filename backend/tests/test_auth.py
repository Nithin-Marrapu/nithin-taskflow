"""Login and token tests."""

from tests.conftest import PASSWORD, login


def test_login_success_returns_token_and_user(client, admin):
    response = client.post("/api/auth/login", data={"username": admin.email, "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == admin.email
    assert "password" not in body["user"] and "hashed_password" not in body["user"]


def test_login_email_is_case_insensitive(client, admin):
    response = client.post("/api/auth/login", data={"username": admin.email.upper(), "password": PASSWORD})
    assert response.status_code == 200


def test_login_wrong_password_is_rejected(client, admin):
    response = client.post("/api/auth/login", data={"username": admin.email, "password": "wrong-password"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_unknown_email_gives_same_error(client):
    response = client.post("/api/auth/login", data={"username": "nobody@company.com", "password": "whatever1"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_deactivated_user_cannot_log_in(client, make_user):
    user = make_user("Former Employee", active=False)
    response = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD})
    assert response.status_code == 401
    assert "deactivated" in response.json()["detail"]


def test_me_returns_logged_in_user(client, employee):
    response = client.get("/api/auth/me", headers=login(client, employee))
    assert response.status_code == 200
    assert response.json()["role"] == "employee"


def test_protected_route_without_token_is_rejected(client):
    assert client.get("/api/projects").status_code == 401


def test_protected_route_with_garbage_token_is_rejected(client):
    response = client.get("/api/projects", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid authentication token."
