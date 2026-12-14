"""
CRUD + authorization tests for the user-management endpoints (issue #13).

Complements tests/test_auth.py (which covers register/login/me/role-gating) by
exercising /users/* (list, get, update, delete) and the role hierarchy.

Auth note: the enforcement middleware is bypassed under TESTING, but the
per-route dependencies (get_current_active_user / require_admin / require_brewer)
still run, so these tests authenticate with real bearer tokens.
"""

from auth import get_password_hash
from Database.Models.users import Users, UserRole


def _make_user(db_session, username, role, password="pw-123456"):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(password),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _token(client, username, password="pw-123456"):
    resp = client.post("/auth/token", data={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# /auth/token
# ---------------------------------------------------------------------------
def test_login_with_wrong_password_is_401(client, db_session):
    _make_user(db_session, "wrongpw", UserRole.viewer)
    resp = client.post(
        "/auth/token", data={"username": "wrongpw", "password": "not-it"}
    )
    assert resp.status_code == 401


def test_login_unknown_user_is_401(client):
    resp = client.post(
        "/auth/token", data={"username": "ghost", "password": "whatever"}
    )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /users  (admin only)
# ---------------------------------------------------------------------------
def test_admin_can_list_users(client, db_session):
    _make_user(db_session, "admin1", UserRole.admin)
    _make_user(db_session, "viewer1", UserRole.viewer)
    token = _token(client, "admin1")
    resp = client.get("/users", headers=_auth(token))
    assert resp.status_code == 200
    usernames = {u["username"] for u in resp.json()}
    assert {"admin1", "viewer1"} <= usernames


def test_list_users_without_token_is_401(client):
    assert client.get("/users").status_code == 401


# ---------------------------------------------------------------------------
# GET /users/{id}
# ---------------------------------------------------------------------------
def test_user_can_get_own_profile(client, db_session):
    user = _make_user(db_session, "selfget", UserRole.viewer)
    token = _token(client, "selfget")
    resp = client.get(f"/users/{user.id}", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["username"] == "selfget"


def test_non_admin_cannot_get_other_profile(client, db_session):
    _make_user(db_session, "nosy", UserRole.viewer)
    other = _make_user(db_session, "victim", UserRole.viewer)
    token = _token(client, "nosy")
    resp = client.get(f"/users/{other.id}", headers=_auth(token))
    assert resp.status_code == 403


def test_admin_can_get_any_profile(client, db_session):
    _make_user(db_session, "admin2", UserRole.admin)
    other = _make_user(db_session, "someone", UserRole.viewer)
    token = _token(client, "admin2")
    resp = client.get(f"/users/{other.id}", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["username"] == "someone"


def test_get_missing_user_is_404(client, db_session):
    _make_user(db_session, "admin3", UserRole.admin)
    token = _token(client, "admin3")
    resp = client.get("/users/999999", headers=_auth(token))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PUT /users/{id}
# ---------------------------------------------------------------------------
def test_user_can_update_own_profile(client, db_session):
    user = _make_user(db_session, "selfedit", UserRole.viewer)
    token = _token(client, "selfedit")
    resp = client.put(
        f"/users/{user.id}",
        json={"first_name": "Edited"},
        headers=_auth(token),
    )
    assert resp.status_code == 200
    assert resp.json()["first_name"] == "Edited"


def test_password_change_takes_effect(client, db_session):
    """A self password change, which now carries the current password (#436).

    This test used to change its own password with nothing but the new one, and
    that is the behaviour the escalation fix deliberately removes: a token
    lifted from a browser must not be enough to lock the owner out of their own
    account. The contract it asserts therefore changed with the fix rather than
    the test being bent to fit it -- the refusals it used to allow are under
    test in ``test_users_permissions.py``.
    """
    user = _make_user(db_session, "pwchange", UserRole.viewer)
    token = _token(client, "pwchange")
    resp = client.put(
        f"/users/{user.id}",
        json={"password": "brand-new-pass", "current_password": "pw-123456"},
        headers=_auth(token),
    )
    assert resp.status_code == 200
    # Old password no longer works, new one does.
    assert (
        client.post(
            "/auth/token", data={"username": "pwchange", "password": "pw-123456"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/token", data={"username": "pwchange", "password": "brand-new-pass"}
        ).status_code
        == 200
    )


def test_non_admin_cannot_update_other_user(client, db_session):
    _make_user(db_session, "editor", UserRole.viewer)
    other = _make_user(db_session, "target", UserRole.viewer)
    token = _token(client, "editor")
    resp = client.put(
        f"/users/{other.id}", json={"first_name": "Nope"}, headers=_auth(token)
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# DELETE /users/{id}  (admin only)
# ---------------------------------------------------------------------------
def test_admin_can_delete_user(client, db_session):
    _make_user(db_session, "admin4", UserRole.admin)
    victim = _make_user(db_session, "deleteme", UserRole.viewer)
    token = _token(client, "admin4")
    resp = client.delete(f"/users/{victim.id}", headers=_auth(token))
    assert resp.status_code == 204
    # Confirm it's gone.
    assert (
        client.get(f"/users/{victim.id}", headers=_auth(token)).status_code == 404
    )


def test_non_admin_cannot_delete_user(client, db_session):
    _make_user(db_session, "plainuser", UserRole.viewer)
    other = _make_user(db_session, "keepme", UserRole.viewer)
    token = _token(client, "plainuser")
    resp = client.delete(f"/users/{other.id}", headers=_auth(token))
    assert resp.status_code == 403


def test_admin_delete_missing_user_is_404(client, db_session):
    _make_user(db_session, "admin5", UserRole.admin)
    token = _token(client, "admin5")
    assert client.delete("/users/999999", headers=_auth(token)).status_code == 404


# ---------------------------------------------------------------------------
# Role hierarchy: require_brewer accepts brewer and admin, rejects viewer.
# ---------------------------------------------------------------------------
def test_brewer_endpoint_allows_brewer(client, db_session):
    _make_user(db_session, "brewer1", UserRole.brewer)
    token = _token(client, "brewer1")
    assert client.get("/brewer/test", headers=_auth(token)).status_code == 200


def test_brewer_endpoint_allows_admin(client, db_session):
    _make_user(db_session, "admin6", UserRole.admin)
    token = _token(client, "admin6")
    assert client.get("/brewer/test", headers=_auth(token)).status_code == 200


def test_brewer_endpoint_rejects_viewer(client, db_session):
    _make_user(db_session, "viewer2", UserRole.viewer)
    token = _token(client, "viewer2")
    assert client.get("/brewer/test", headers=_auth(token)).status_code == 403
