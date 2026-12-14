"""An account whose e-mail is on a reserved domain can still use the app (#568).

email-validator refuses special-use domains (``.local``, ``.invalid``, ``.test``,
``.localhost``...), and ``UserResponse`` used ``EmailStr``. The first admin is
seeded from ``HOPPYBREW_ADMIN_EMAIL`` without going through the schema, so an
``admin@brewery.local`` could sign in and then got a 500 from ``/auth/me`` --
the app shell never loaded -- and every admin got a 500 from ``GET /users/``.

The response now renders what is stored. Input still validates: the API does
not hand out new addresses on reserved domains.
"""

from types import SimpleNamespace

import pytest

from auth import get_password_hash
from Database.Models.users import Users, UserRole
from modules.admin_account import ADMIN_SEEDED, seed_or_reset_admin

RESERVED = "admin@brewery.local"


def _seed_admin(db_session, email=RESERVED):
    settings = SimpleNamespace(
        ADMIN_USERNAME="admin",
        ADMIN_EMAIL=email,
        ADMIN_PASSWORD="seed-pass-123",
        ADMIN_RESET=False,
    )
    assert seed_or_reset_admin(db_session, settings) == ADMIN_SEEDED


def _headers(client, username="admin", password="seed-pass-123"):
    resp = client.post("/auth/token", data={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_me_answers_for_a_bootstrap_admin_on_a_local_domain(client, db_session):
    _seed_admin(db_session)
    me = client.get("/auth/me", headers=_headers(client))

    assert me.status_code == 200, me.text
    assert me.json()["email"] == RESERVED
    assert me.json()["role"] == "admin"


@pytest.mark.parametrize(
    "email", ["brewer@cellar.invalid", "brewer@home.test", "brewer@pi.localhost"]
)
def test_the_account_list_renders_reserved_addresses(client, db_session, email):
    _seed_admin(db_session, email="admin@example.com")
    db_session.add(
        Users(
            username="brewer",
            email=email,
            hashed_password=get_password_hash("brewer-pass-1"),
            role=UserRole.brewer,
            is_active=True,
        )
    )
    db_session.commit()

    listed = client.get("/users", headers=_headers(client))
    assert listed.status_code == 200, listed.text
    assert email in [u["email"] for u in listed.json()]


def test_editing_that_admin_without_touching_the_email_works(client, db_session):
    """The Users page sends only changed fields, so a rename never re-checks it."""
    _seed_admin(db_session)
    headers = _headers(client)
    me = client.get("/auth/me", headers=headers).json()

    resp = client.put(
        f"/users/{me['id']}", json={"first_name": "Head"}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["first_name"] == "Head"
    assert resp.json()["email"] == RESERVED


def test_a_new_address_on_a_reserved_domain_is_still_refused(client, db_session):
    """Input keeps the check: nothing typed into the app gets a reserved domain."""
    _seed_admin(db_session, email="admin@example.com")
    headers = _headers(client)

    created = client.post(
        "/auth/register",
        json={
            "username": "newbrewer",
            "email": "newbrewer@brewery.local",
            "password": "brewer-pass-1",
            "role": "brewer",
        },
        headers=headers,
    )
    assert created.status_code == 422

    me = client.get("/auth/me", headers=headers).json()
    changed = client.put(
        f"/users/{me['id']}", json={"email": "admin@brewery.invalid"}, headers=headers
    )
    assert changed.status_code == 422
