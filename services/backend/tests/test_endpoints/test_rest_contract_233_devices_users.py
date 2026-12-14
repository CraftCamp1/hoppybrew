"""The REST contract (#233) for devices, readings, water profiles and users.

The convention: a create answers ``201`` with the created row, a delete
answers ``204`` with no body, resources are plural kebab-case with no
trailing slash. This file pins it, from the OpenAPI document, for the routers
this slice covers. Each router's own test file checks the behaviour.

Notifications are in the slice too, and need nothing: they have no create and
no delete. ``PUT /notifications/settings`` writes the caller's one settings
row and answers it with 200.
"""

import logging

import pytest

from auth import get_password_hash
from Database.Models.users import Users, UserRole
from main import app

# Every DELETE of the routers in this slice, as the OpenAPI document names it.
DELETES = [
    "/api/devices/{device_id}",
    "/api/devices/{device_id}/calibration",
    "/api/fermentation/readings/{reading_id}",
    "/api/water-profiles/{profile_id}",
    "/api/users/{user_id}",
]

# Every create of the routers in this slice.
CREATES = [
    "/api/devices",
    "/api/batches/{batch_id}/fermentation/readings",
    "/api/water-profiles",
    "/api/water-profiles/{profile_id}/duplicate",
    "/api/auth/register",
]


@pytest.fixture(scope="module")
def paths():
    return app.openapi()["paths"]


@pytest.mark.parametrize("path", DELETES)
def test_a_delete_answers_204_with_no_body(paths, path):
    responses = paths[path]["delete"]["responses"]
    assert "204" in responses, sorted(responses)
    assert "200" not in responses
    assert "content" not in responses["204"]


@pytest.mark.parametrize("path", CREATES)
def test_a_create_answers_201(paths, path):
    responses = paths[path]["post"]["responses"]
    assert "201" in responses, sorted(responses)
    assert "200" not in responses


def test_no_route_in_the_document_ends_in_a_slash(paths):
    assert [p for p in paths if p.endswith("/") and p != "/"] == []


# --------------------------------------------------------------------------- #
# GET /users, and the old GET /users/ kept for one release
# --------------------------------------------------------------------------- #


def _admin_headers(client, db_session):
    db_session.add(
        Users(
            username="contract_admin",
            email="contract_admin@example.com",
            hashed_password=get_password_hash("pw-123456"),
            role=UserRole.admin,
            is_active=True,
        )
    )
    db_session.commit()
    token = client.post(
        "/auth/token", data={"username": "contract_admin", "password": "pw-123456"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_the_user_list_answers_at_users_without_a_redirect(client, db_session):
    headers = _admin_headers(client, db_session)
    resp = client.get("/users", headers=headers, follow_redirects=False)
    assert resp.status_code == 200, resp.text
    assert "contract_admin" in {u["username"] for u in resp.json()}


def test_the_old_trailing_slash_still_answers_and_says_it_is_deprecated(
    client, db_session, caplog
):
    headers = _admin_headers(client, db_session)
    with caplog.at_level(logging.WARNING):
        resp = client.get(
            "/users/", params={"limit": 1}, headers=headers, follow_redirects=False
        )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 1
    assert resp.headers["X-Total-Count"] == "1"
    assert resp.headers["Deprecation"] == "true"
    warnings = [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and "deprecated" in r.getMessage()
    ]
    assert warnings == ["deprecated path GET /api/users/ called; use GET /api/users"]


def test_the_old_trailing_slash_is_still_admin_only(client):
    assert client.get("/users/", follow_redirects=False).status_code == 401
