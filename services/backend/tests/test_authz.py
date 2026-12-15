"""Router-level authorization enforcement tests (issue #217).

The guards in ``auth.require_active_user`` / ``auth.require_writer`` are gated on
``settings.AUTH_ENABLED``, which the test harness sets False so the rest of the
suite runs unauthenticated. The ``auth_enabled`` fixture flips it True to
exercise the real enforcement path, and monkeypatch restores it afterwards.
"""

import pytest

import config
from main import _build_public_auth_paths, _docs_config
from auth import get_password_hash
from Database.Models.users import Users, UserRole


@pytest.fixture
def auth_enabled(monkeypatch):
    """Enable router-level auth enforcement for the duration of a test."""
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    yield


def _make_user(db_session, username, role, is_active=True, password="pw12345678"):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(password),
        role=role,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _token(client, username, password="pw12345678"):
    resp = client.post(
        "/auth/token", data={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# --- writer-guarded router (devices) ---------------------------------------


def test_writer_router_requires_token(client, auth_enabled):
    """No token -> 401 on a writer-guarded router."""
    resp = client.get("/devices")
    assert resp.status_code == 401


def test_viewer_cannot_access_writer_router(client, db_session, auth_enabled):
    """A valid viewer token -> 403 on a writer-guarded router."""
    _make_user(db_session, "viewer_w", UserRole.viewer)
    resp = client.get("/devices", headers=_auth(_token(client, "viewer_w")))
    assert resp.status_code == 403


def test_brewer_can_access_writer_router(client, db_session, auth_enabled):
    """A brewer (writer) token passes the writer guard."""
    _make_user(db_session, "brewer_w", UserRole.brewer)
    resp = client.get("/devices", headers=_auth(_token(client, "brewer_w")))
    assert resp.status_code == 200


def test_admin_can_access_writer_router(client, db_session, auth_enabled):
    """An admin token also passes the writer guard."""
    _make_user(db_session, "admin_w", UserRole.admin)
    resp = client.get("/devices", headers=_auth(_token(client, "admin_w")))
    assert resp.status_code == 200


# --- read-guarded router (styles) ------------------------------------------


def test_read_router_requires_token(client, auth_enabled):
    """No token -> 401 on a read-guarded router."""
    resp = client.get("/styles")
    assert resp.status_code == 401


def test_viewer_can_read_read_router(client, db_session, auth_enabled):
    """A viewer (any active user) can reach a read-guarded router."""
    _make_user(db_session, "viewer_r", UserRole.viewer)
    resp = client.get("/styles", headers=_auth(_token(client, "viewer_r")))
    assert resp.status_code == 200


# --- active-user / still-valid-JWT enforcement (AC2) ------------------------


def test_deleted_user_token_rejected(client, db_session, auth_enabled):
    """A still-valid JWT for a since-deleted user is rejected (401)."""
    _make_user(db_session, "ghost", UserRole.brewer)
    token = _token(client, "ghost")
    db_session.query(Users).filter(Users.username == "ghost").delete()
    db_session.commit()
    resp = client.get("/devices", headers=_auth(token))
    assert resp.status_code == 401


def test_deactivated_user_token_rejected(client, db_session, auth_enabled):
    """A still-valid JWT for a deactivated user is rejected (403)."""
    user = _make_user(db_session, "disabled", UserRole.brewer)
    token = _token(client, "disabled")
    user.is_active = False
    db_session.add(user)
    db_session.commit()
    resp = client.get("/devices", headers=_auth(token))
    assert resp.status_code == 403


# --- gate: guards are no-ops when auth is disabled --------------------------


def test_guards_are_noop_when_auth_disabled(client, db_session):
    """With AUTH_ENABLED false (the suite default) the guards do not block."""
    assert config.settings.AUTH_ENABLED is False
    assert client.get("/devices").status_code == 200
    assert client.get("/styles").status_code == 200


# --- docs / OpenAPI gating in production (AC3) & allowlist (AC4) ------------


def test_docs_disabled_in_production():
    prod = _docs_config(True)
    assert prod == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    dev = _docs_config(False)
    assert dev["docs_url"] == "/docs"
    assert dev["redoc_url"] == "/redoc"
    assert dev["openapi_url"] == "/openapi.json"


def test_public_allowlist_excludes_docs_in_production():
    prod = _build_public_auth_paths(True)
    assert "/docs" not in prod
    assert "/openapi.json" not in prod
    # Genuinely public paths remain public.
    assert "/health" in prod
    assert "/api/auth/token" in prod
    # ...and only under /api: the root mount of the router is gone (#378).
    assert "/auth/token" not in prod

    # Outside production the docs need a sign-in by default (2.1.0) and are
    # public only with API_DOCS=public.
    dev = _build_public_auth_paths(False)
    assert "/docs" not in dev
    assert "/openapi.json" not in dev
    public = _build_public_auth_paths(False, "public")
    assert "/docs" in public
    assert "/openapi.json" in public


def test_api_docs_off_disables_them_outside_production():
    assert _docs_config(False, "off") == {
        "docs_url": None, "redoc_url": None, "openapi_url": None
    }
    assert _docs_config(False, "signed-in")["openapi_url"] == "/openapi.json"
    assert _docs_config(True, "public")["openapi_url"] is None


def test_api_docs_rejects_an_unknown_value(monkeypatch):
    monkeypatch.setenv("API_DOCS", "everyone")
    with pytest.raises(ValueError, match="API_DOCS"):
        config.Settings()
