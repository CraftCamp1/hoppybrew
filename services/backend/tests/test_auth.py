"""
Test authentication endpoints
"""

from auth import get_password_hash
from Database.Models.users import Users, UserRole


def _admin_token(client, db_session):
    """Create an admin and return a bearer token (registration is admin-only)."""
    db_session.add(
        Users(
            username="rootadmin",
            email="rootadmin@example.com",
            hashed_password=get_password_hash("adminpass123"),
            role=UserRole.admin,
            is_active=True,
        )
    )
    db_session.commit()
    resp = client.post(
        "/auth/token", data={"username": "rootadmin", "password": "adminpass123"}
    )
    return resp.json()["access_token"]


def test_user_registration_requires_admin(client):
    """Public (unauthenticated) registration is rejected."""
    user_data = {
        "username": "testuser",
        "email": "test@example.com",
        "password": "testpassword123",
        "role": "viewer",
    }
    response = client.post("/auth/register", json=user_data)
    assert response.status_code in (401, 403)


def test_admin_can_register_user(client, db_session):
    """An admin can create a new user."""
    token = _admin_token(client, db_session)
    user_data = {
        "username": "testuser",
        "email": "test@example.com",
        "password": "testpassword123",
        "first_name": "Test",
        "last_name": "User",
        "role": "viewer",
    }
    response = client.post(
        "/auth/register", json=user_data, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == "testuser"
    assert data["email"] == "test@example.com"
    assert "password" not in data


def test_user_login(client, db_session):
    """Test user login"""
    # Create a test user first
    hashed_password = get_password_hash("testpassword123")
    user = Users(
        username="loginuser",
        email="login@example.com",
        hashed_password=hashed_password,
        role=UserRole.viewer,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    # Test login
    response = client.post(
        "/auth/token", data={"username": "loginuser", "password": "testpassword123"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_get_current_user(client, db_session):
    """Test getting current user information"""
    # Create and login user
    hashed_password = get_password_hash("testpassword123")
    user = Users(
        username="currentuser",
        email="current@example.com",
        hashed_password=hashed_password,
        role=UserRole.brewer,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    # Login to get token
    response = client.post(
        "/auth/token", data={"username": "currentuser", "password": "testpassword123"}
    )
    token = response.json()["access_token"]

    # Test getting current user
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "currentuser"
    assert data["role"] == "brewer"


def test_protected_endpoint_without_token(client):
    """Test that protected endpoints require authentication"""
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_admin_endpoint_requires_admin_role(client, db_session):
    """Test that admin endpoints require admin role"""
    # Create a regular user
    hashed_password = get_password_hash("testpassword123")
    user = Users(
        username="regularuser",
        email="regular@example.com",
        hashed_password=hashed_password,
        role=UserRole.viewer,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    # Login as regular user
    response = client.post(
        "/auth/token", data={"username": "regularuser", "password": "testpassword123"}
    )
    token = response.json()["access_token"]

    # Try to access admin endpoint (list users)
    response = client.get("/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_sign_in_lasts_seven_days_by_default(monkeypatch):
    """With nothing set in the environment a sign-in lasts 7 days, not 30 minutes."""
    from config import DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES, Settings

    monkeypatch.delenv("ACCESS_TOKEN_EXPIRE_MINUTES", raising=False)
    assert DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES == 7 * 24 * 60
    assert Settings().ACCESS_TOKEN_EXPIRE_MINUTES == 10080

    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "45")
    assert Settings().ACCESS_TOKEN_EXPIRE_MINUTES == 45


def test_login_token_expiry_follows_the_setting(client, db_session):
    """The token handed out at login carries the configured lifetime."""
    from datetime import datetime, timezone

    import jwt

    import auth

    db_session.add(
        Users(
            username="longsession",
            email="longsession@example.com",
            hashed_password=get_password_hash("testpassword123"),
            role=UserRole.viewer,
            is_active=True,
        )
    )
    db_session.commit()

    response = client.post(
        "/auth/token", data={"username": "longsession", "password": "testpassword123"}
    )
    assert response.status_code == 200
    payload = jwt.decode(
        response.json()["access_token"], auth.SECRET_KEY, algorithms=[auth.ALGORITHM]
    )
    lifetime = payload["exp"] - datetime.now(timezone.utc).timestamp()
    expected = auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert abs(lifetime - expected) < 60


def test_long_lived_token_stops_working_when_account_is_deactivated(client, db_session):
    """A 7-day token must not outlive the account: deactivation shuts it out at once."""
    user = Users(
        username="leaver",
        email="leaver@example.com",
        hashed_password=get_password_hash("testpassword123"),
        role=UserRole.viewer,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    token = client.post(
        "/auth/token", data={"username": "leaver", "password": "testpassword123"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/me", headers=headers).status_code == 200

    user.is_active = False
    db_session.commit()
    assert client.get("/auth/me", headers=headers).status_code in (400, 401, 403)
