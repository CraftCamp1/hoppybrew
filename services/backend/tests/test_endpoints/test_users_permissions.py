"""Field-level permissions and the lockout guards on /users/* (GitHub #436).

Three rules are under test here, and each one closed a hole that was reachable
with a plain curl against release 17:

1. **A non-admin cannot grant itself anything.** ``UserUpdate`` carries the
   whole row, and the endpoint only checked "self or admin", so
   ``PUT /users/<own id> {"role": "admin"}`` answered 200 and the caller was an
   admin. Live grew a second account with the ``brewer`` role on 2026-10-25,
   which is what turned this from theory into an open door.

2. **Nobody can remove the last active admin.** Demote, deactivate or delete
   and the install is in the ``ADMIN_MISSING`` state from
   ``modules/admin_account.py``: no login works, ``/health`` is ``degraded``,
   and the way back is an env var plus a container restart.

3. **Your own password needs your current password.** A token lifted from a
   browser could otherwise be turned into a permanent takeover.

Auth note (same as ``test_users.py``): the enforcement middleware is bypassed
under TESTING, but the per-route dependencies still run, so every test here
authenticates with a real bearer token.
"""

import pytest

from auth import get_password_hash
from Database.Models.users import Users, UserRole

PASSWORD = "pw-123456789"


def _make_user(db_session, username, role, is_active=True, password=PASSWORD):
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


def _token(client, username, password=PASSWORD):
    resp = client.post("/auth/token", data={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _row(db_session, user_id):
    """Re-read a row from the database, bypassing the identity map."""
    db_session.expire_all()
    return db_session.query(Users).filter(Users.id == user_id).first()


# ---------------------------------------------------------------------------
# 1. A non-admin cannot change role, is_active or username -- not even its own
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "admin"),
        ("is_active", False),
        ("username", "renamed"),
    ],
)
def test_brewer_cannot_change_admin_only_field_on_own_account(
    client, db_session, field, value
):
    """The escalation itself, and the two fields next to it in the schema."""
    user = _make_user(db_session, "selfpromote", UserRole.brewer)
    before = getattr(_row(db_session, user.id), field)

    resp = client.put(
        f"/users/{user.id}",
        json={field: value},
        headers=_auth(_token(client, "selfpromote")),
    )

    assert resp.status_code == 403, resp.text
    assert "administrator" in resp.json()["detail"]
    # And the row is untouched: a 403 that still wrote would be the same bug.
    assert getattr(_row(db_session, user.id), field) == before


def test_brewer_promoting_itself_is_refused_even_with_a_valid_role_value(
    client, db_session
):
    """`role: brewer` is refused too: the field is closed, not the value.

    Deliberate. "Refuse the field" is a rule a reader can check against the
    code; "refuse the field unless the value happens to match what is stored"
    needs the database to evaluate and leaves the interesting case to a diff.
    """
    user = _make_user(db_session, "samerole", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"role": "brewer"},
        headers=_auth(_token(client, "samerole")),
    )
    assert resp.status_code == 403


def test_brewer_may_still_edit_its_own_name_and_email(client, db_session):
    """The fields My account offers stay open to everyone."""
    user = _make_user(db_session, "selfname", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={
            "first_name": "Alice",
            "last_name": "Example",
            "email": "new-address@example.com",
        },
        headers=_auth(_token(client, "selfname")),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["full_name"] == "Alice Example"
    assert body["email"] == "new-address@example.com"
    assert body["role"] == "brewer"


def test_viewer_cannot_change_own_role(client, db_session):
    """Same rule one rung down the role ladder."""
    user = _make_user(db_session, "selfviewer", UserRole.viewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"role": "admin"},
        headers=_auth(_token(client, "selfviewer")),
    )
    assert resp.status_code == 403
    assert _row(db_session, user.id).role == UserRole.viewer


def test_brewer_cannot_edit_another_account_at_all(client, db_session):
    """Unchanged from release 17, and kept under test next to the new rules."""
    _make_user(db_session, "brewer_nosy", UserRole.brewer)
    other = _make_user(db_session, "brewer_victim", UserRole.brewer)
    resp = client.put(
        f"/users/{other.id}",
        json={"first_name": "Nope"},
        headers=_auth(_token(client, "brewer_nosy")),
    )
    assert resp.status_code == 403


def test_admin_may_change_role_is_active_and_username(client, db_session):
    """What the Users page does, and the only caller allowed to do it."""
    _make_user(db_session, "admin_editor", UserRole.admin)
    target = _make_user(db_session, "target_user", UserRole.viewer)
    token = _token(client, "admin_editor")

    resp = client.put(
        f"/users/{target.id}",
        json={"role": "brewer", "is_active": False, "username": "target_renamed"},
        headers=_auth(token),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["role"] == "brewer"
    assert body["is_active"] is False
    assert body["username"] == "target_renamed"

    # Read back off the row, not off the response: the role column is declared
    # with the model's enum and the request carried the schema's.
    stored = _row(db_session, target.id)
    assert stored.role == UserRole.brewer
    assert stored.is_active is False


def test_admin_renaming_to_a_taken_username_is_400(client, db_session):
    """A duplicate is the register endpoint's sentence, not an IntegrityError."""
    _make_user(db_session, "admin_dup", UserRole.admin)
    _make_user(db_session, "taken_name", UserRole.viewer)
    victim = _make_user(db_session, "rename_me", UserRole.viewer)
    resp = client.put(
        f"/users/{victim.id}",
        json={"username": "taken_name"},
        headers=_auth(_token(client, "admin_dup")),
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Username already registered"


def test_admin_setting_a_taken_email_is_400(client, db_session):
    _make_user(db_session, "admin_dup_mail", UserRole.admin)
    _make_user(db_session, "mail_owner", UserRole.viewer)
    victim = _make_user(db_session, "mail_changer", UserRole.viewer)
    resp = client.put(
        f"/users/{victim.id}",
        json={"email": "mail_owner@example.com"},
        headers=_auth(_token(client, "admin_dup_mail")),
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Email already registered"


def test_keeping_your_own_email_is_not_a_duplicate(client, db_session):
    """Sending the address already on the row must not refuse itself."""
    user = _make_user(db_session, "same_mail", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"email": "same_mail@example.com", "first_name": "Still Me"},
        headers=_auth(_token(client, "same_mail")),
    )
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 2. The last active admin cannot be demoted, deactivated or deleted
# ---------------------------------------------------------------------------
def test_last_admin_cannot_demote_itself(client, db_session):
    admin = _make_user(db_session, "only_admin", UserRole.admin)
    _make_user(db_session, "a_brewer", UserRole.brewer)

    resp = client.put(
        f"/users/{admin.id}",
        json={"role": "brewer"},
        headers=_auth(_token(client, "only_admin")),
    )
    assert resp.status_code == 409, resp.text
    assert "only active administrator" in resp.json()["detail"]
    assert _row(db_session, admin.id).role == UserRole.admin


def test_last_admin_cannot_deactivate_itself(client, db_session):
    admin = _make_user(db_session, "only_admin2", UserRole.admin)
    resp = client.put(
        f"/users/{admin.id}",
        json={"is_active": False},
        headers=_auth(_token(client, "only_admin2")),
    )
    assert resp.status_code == 409
    assert _row(db_session, admin.id).is_active is True


def test_last_admin_cannot_be_deleted(client, db_session):
    admin = _make_user(db_session, "only_admin3", UserRole.admin)
    resp = client.delete(
        f"/users/{admin.id}", headers=_auth(_token(client, "only_admin3"))
    )
    assert resp.status_code == 409
    assert _row(db_session, admin.id) is not None


def test_a_disabled_admin_does_not_count_as_a_second_admin(client, db_session):
    """The guard counts *active* admins, because a disabled one cannot log in."""
    admin = _make_user(db_session, "active_admin", UserRole.admin)
    _make_user(db_session, "disabled_admin", UserRole.admin, is_active=False)

    resp = client.put(
        f"/users/{admin.id}",
        json={"role": "brewer"},
        headers=_auth(_token(client, "active_admin")),
    )
    assert resp.status_code == 409


def test_with_a_second_active_admin_demotion_is_allowed(client, db_session):
    """The guard is about the last one, not about admins in general."""
    admin = _make_user(db_session, "admin_one", UserRole.admin)
    _make_user(db_session, "admin_two", UserRole.admin)

    resp = client.put(
        f"/users/{admin.id}",
        json={"role": "brewer"},
        headers=_auth(_token(client, "admin_one")),
    )
    assert resp.status_code == 200, resp.text
    assert _row(db_session, admin.id).role == UserRole.brewer


def test_with_a_second_active_admin_deactivation_is_allowed(client, db_session):
    admin = _make_user(db_session, "admin_three", UserRole.admin)
    _make_user(db_session, "admin_four", UserRole.admin)
    resp = client.put(
        f"/users/{admin.id}",
        json={"is_active": False},
        headers=_auth(_token(client, "admin_three")),
    )
    assert resp.status_code == 200, resp.text


def test_with_a_second_active_admin_deleting_the_other_one_is_allowed(
    client, db_session
):
    _make_user(db_session, "admin_five", UserRole.admin)
    other = _make_user(db_session, "admin_six", UserRole.admin)
    resp = client.delete(
        f"/users/{other.id}", headers=_auth(_token(client, "admin_five"))
    )
    assert resp.status_code == 204
    assert _row(db_session, other.id) is None


def test_deactivating_a_non_admin_is_never_a_lockout(client, db_session):
    """Only an admin row can be the last admin; a brewer is always disableable."""
    _make_user(db_session, "admin_seven", UserRole.admin)
    brewer = _make_user(db_session, "disable_me", UserRole.brewer)
    resp = client.put(
        f"/users/{brewer.id}",
        json={"is_active": False},
        headers=_auth(_token(client, "admin_seven")),
    )
    assert resp.status_code == 200, resp.text
    assert _row(db_session, brewer.id).is_active is False


def test_admin_cannot_delete_the_account_it_is_signed_in_with(client, db_session):
    """Even with a second admin: a live token for a deleted row is a dead end."""
    admin = _make_user(db_session, "admin_self_del", UserRole.admin)
    _make_user(db_session, "admin_spare", UserRole.admin)
    resp = client.delete(
        f"/users/{admin.id}", headers=_auth(_token(client, "admin_self_del"))
    )
    assert resp.status_code == 409
    assert "signed in with" in resp.json()["detail"]
    assert _row(db_session, admin.id) is not None


# ---------------------------------------------------------------------------
# 3. Changing your own password needs your current one
# ---------------------------------------------------------------------------
def test_own_password_change_without_current_password_is_400(client, db_session):
    user = _make_user(db_session, "pw_self", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"password": "a-new-password"},
        headers=_auth(_token(client, "pw_self")),
    )
    assert resp.status_code == 400, resp.text
    assert "current password" in resp.json()["detail"].lower()
    # The old password still works, i.e. nothing was written.
    assert (
        client.post(
            "/auth/token", data={"username": "pw_self", "password": PASSWORD}
        ).status_code
        == 200
    )


def test_own_password_change_with_the_wrong_current_password_is_403(client, db_session):
    user = _make_user(db_session, "pw_wrong", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"password": "a-new-password", "current_password": "not-the-one"},
        headers=_auth(_token(client, "pw_wrong")),
    )
    assert resp.status_code == 403, resp.text
    assert "not correct" in resp.json()["detail"]
    assert (
        client.post(
            "/auth/token", data={"username": "pw_wrong", "password": PASSWORD}
        ).status_code
        == 200
    )


def test_own_password_change_with_the_right_current_password_works(client, db_session):
    user = _make_user(db_session, "pw_right", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"password": "a-new-password", "current_password": PASSWORD},
        headers=_auth(_token(client, "pw_right")),
    )
    assert resp.status_code == 200, resp.text
    assert (
        client.post(
            "/auth/token", data={"username": "pw_right", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/token", data={"username": "pw_right", "password": "a-new-password"}
        ).status_code
        == 200
    )


def test_an_admin_changing_its_own_password_also_needs_the_current_one(
    client, db_session
):
    """Being an admin is not an exemption: this is still a self password change."""
    admin = _make_user(db_session, "admin_pw", UserRole.admin)
    resp = client.put(
        f"/users/{admin.id}",
        json={"password": "admin-new-password"},
        headers=_auth(_token(client, "admin_pw")),
    )
    assert resp.status_code == 400


def test_admin_resets_another_users_password_without_a_current_password(
    client, db_session
):
    """The reset an admin is for: they do not know the user's old password."""
    _make_user(db_session, "admin_reset", UserRole.admin)
    victim = _make_user(db_session, "forgot_pw", UserRole.brewer)
    resp = client.put(
        f"/users/{victim.id}",
        json={"password": "reset-by-admin"},
        headers=_auth(_token(client, "admin_reset")),
    )
    assert resp.status_code == 200, resp.text
    assert (
        client.post(
            "/auth/token", data={"username": "forgot_pw", "password": "reset-by-admin"}
        ).status_code
        == 200
    )


def test_a_password_shorter_than_the_minimum_is_refused(client, db_session):
    user = _make_user(db_session, "pw_short", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"password": "short", "current_password": PASSWORD},
        headers=_auth(_token(client, "pw_short")),
    )
    assert resp.status_code == 422, resp.text


def test_current_password_is_never_stored_or_returned(client, db_session):
    """It is a credential in a request body, not a column."""
    user = _make_user(db_session, "pw_leak", UserRole.brewer)
    resp = client.put(
        f"/users/{user.id}",
        json={"first_name": "Leaky", "current_password": PASSWORD},
        headers=_auth(_token(client, "pw_leak")),
    )
    assert resp.status_code == 200, resp.text
    assert "current_password" not in resp.json()
    assert "password" not in resp.json()
    assert not hasattr(_row(db_session, user.id), "current_password")


# ---------------------------------------------------------------------------
# Deactivation is a closed door, not a confusing one
# ---------------------------------------------------------------------------
def test_a_deactivated_user_cannot_log_in(client, db_session):
    """``authenticate_user`` only checks the password; the endpoint checks the flag.

    Before this, a disabled account received a perfectly good token and then met
    a bare 403 on its first real request -- which reads as a broken app.
    """
    _make_user(db_session, "disabled_user", UserRole.brewer, is_active=False)
    resp = client.post(
        "/auth/token", data={"username": "disabled_user", "password": PASSWORD}
    )
    assert resp.status_code == 403, resp.text
    assert "deactivated" in resp.json()["detail"]
    assert "access_token" not in resp.json()


def test_reactivating_a_user_lets_it_log_in_again(client, db_session):
    _make_user(db_session, "admin_react", UserRole.admin)
    user = _make_user(db_session, "comeback", UserRole.brewer, is_active=False)
    resp = client.put(
        f"/users/{user.id}",
        json={"is_active": True},
        headers=_auth(_token(client, "admin_react")),
    )
    assert resp.status_code == 200, resp.text
    assert (
        client.post(
            "/auth/token", data={"username": "comeback", "password": PASSWORD}
        ).status_code
        == 200
    )


# ---------------------------------------------------------------------------
# Creating a user (the Users page's New user form)
# ---------------------------------------------------------------------------
def test_admin_creates_a_user_with_a_role_and_it_can_log_in(client, db_session):
    _make_user(db_session, "admin_create", UserRole.admin)
    resp = client.post(
        "/auth/register",
        json={
            "username": "fresh_brewer",
            "email": "fresh@example.com",
            "first_name": "Fresh",
            "last_name": "Brewer",
            "role": "brewer",
            "password": "initial-password",
        },
        headers=_auth(_token(client, "admin_create")),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["role"] == "brewer"
    assert (
        client.post(
            "/auth/token",
            data={"username": "fresh_brewer", "password": "initial-password"},
        ).status_code
        == 200
    )


def test_a_brewer_cannot_create_a_user(client, db_session):
    _make_user(db_session, "brewer_creator", UserRole.brewer)
    resp = client.post(
        "/auth/register",
        json={
            "username": "sneaky",
            "email": "sneaky@example.com",
            "role": "admin",
            "password": "initial-password",
        },
        headers=_auth(_token(client, "brewer_creator")),
    )
    assert resp.status_code == 403


def test_a_brewer_cannot_list_users(client, db_session):
    """What the Users page's "admins only" card says, said by the API."""
    _make_user(db_session, "brewer_lister", UserRole.brewer)
    resp = client.get("/users", headers=_auth(_token(client, "brewer_lister")))
    assert resp.status_code == 403


def test_creating_a_user_with_too_short_a_password_is_refused(client, db_session):
    _make_user(db_session, "admin_shortpw", UserRole.admin)
    resp = client.post(
        "/auth/register",
        json={
            "username": "weak",
            "email": "weak@example.com",
            "role": "brewer",
            "password": "short",
        },
        headers=_auth(_token(client, "admin_shortpw")),
    )
    assert resp.status_code == 422
