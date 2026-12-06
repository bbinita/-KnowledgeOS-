import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_register_creates_user_and_session(api_client):
    response = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "New.User@Example.com",
            "password": "Str0ngPass!23",
            "first_name": "New",
            "last_name": "User",
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["email"] == "new.user@example.com"
    assert "password" not in response.data

    user = User.objects.get(email="new.user@example.com")
    assert user.check_password("Str0ngPass!23")

    # Registration logs the user in, so the session can read its own profile.
    me = api_client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.data["email"] == "new.user@example.com"


def test_register_rejects_duplicate_email_case_insensitively(api_client, user):
    response = api_client.post(
        "/api/v1/auth/register/",
        {"email": "ALICE@example.com", "password": "Str0ngPass!23"},
        format="json",
    )
    assert response.status_code == 400
    assert "email" in response.data["error"]["fields"]


def test_register_rejects_weak_password(api_client):
    response = api_client.post(
        "/api/v1/auth/register/",
        {"email": "weak@example.com", "password": "password"},
        format="json",
    )
    assert response.status_code == 400
    assert "password" in response.data["error"]["fields"]


def test_login_logout_flow(api_client, user):
    login = api_client.post(
        "/api/v1/auth/login/",
        {"email": "ALICE@example.com", "password": "S3curePass!23"},
        format="json",
    )
    assert login.status_code == 200
    assert login.data["email"] == "alice@example.com"

    assert api_client.get("/api/v1/auth/me/").status_code == 200

    logout = api_client.post("/api/v1/auth/logout/")
    assert logout.status_code == 204
    assert api_client.get("/api/v1/auth/me/").status_code in (401, 403)


def test_login_rejects_bad_password(api_client, user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"email": "alice@example.com", "password": "wrong-password"},
        format="json",
    )
    assert response.status_code == 401
    assert "Invalid email or password" in response.data["error"]["message"]


def test_profile_update(auth_client):
    response = auth_client.patch(
        "/api/v1/auth/me/", {"first_name": "Alicia", "last_name": "N."}, format="json"
    )
    assert response.status_code == 200
    assert response.data["first_name"] == "Alicia"
    assert response.data["display_name"] == "Alicia N."


def test_csrf_endpoint_sets_cookie(api_client):
    response = api_client.get("/api/v1/auth/csrf/")
    assert response.status_code == 200
    assert response.data["csrfToken"]
    assert "csrftoken" in response.cookies


def test_session_auth_enforces_csrf_for_writes(user):
    """Mirrors the browser contract: cookie session + X-CSRFToken header."""
    client = APIClient(enforce_csrf_checks=True)
    login = client.post(
        "/api/v1/auth/login/",
        {"email": "alice@example.com", "password": "S3curePass!23"},
        format="json",
    )
    assert login.status_code == 200

    blocked = client.post("/api/v1/workspaces/", {"name": "No token"}, format="json")
    assert blocked.status_code == 403

    csrf_token = client.cookies["csrftoken"].value
    allowed = client.post(
        "/api/v1/workspaces/",
        {"name": "With token"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert allowed.status_code == 201
