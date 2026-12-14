"""Recipes and batches belong to somebody (GitHub #444).

Until this change **nothing in the schema referenced ``user.id``**: the install
had accounts and it had brewing data, and no column connected them.

Two things about the harness, because they decide how every test below is
written:

* ``conftest.py`` sets ``AUTH_ENABLED=false`` for the whole suite, so the
  default state here is the auth-off one -- and that is a case worth having
  rather than an obstacle: it is what a dev install and ``yarn dev`` run, and
  the rule is that it leaves ``owner_id`` NULL. The ``auth_enabled`` fixture
  (same shape as ``test_authz.py``) flips it on for the tests that need a
  signed-in user.
* ``require_writer`` is already attached to the recipe and batch routers and
  already returns ``None`` when auth is off, which is why no create path needs
  its own "is auth on?" branch. These tests pin that: the same endpoint, run
  twice, writes an owner or NULL purely on that setting.
"""

from datetime import date, datetime, timezone

import pytest

import config
from auth import get_password_hash
from Database.Models.batches import Batches
from Database.Models.recipes import Recipes
from Database.Models.users import Users, UserRole

PASSWORD = "pw-123456789"


@pytest.fixture
def auth_enabled(monkeypatch):
    """Enable the router-level auth guards for the duration of a test."""
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    yield


def _make_user(db_session, username, role=UserRole.brewer, password=PASSWORD):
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


def _auth(client, username, password=PASSWORD):
    resp = client.post(
        "/auth/token", data={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _recipe_body(name="Owned IPA"):
    return {"name": name, "type": "All Grain", "brewer": "Example", "batch_size": 20.0}


def _batch_body(recipe_id, name="Batch 1", number=1):
    return {
        "recipe_id": recipe_id,
        "batch_name": name,
        "batch_number": number,
        "batch_size": 20.0,
        "brewer": "Alice",
        "brew_date": "2026-10-25",
    }


def _row(db_session, model, row_id):
    db_session.expire_all()
    return db_session.query(model).filter(model.id == row_id).first()


# ---------------------------------------------------------------------------
# 1. Create paths stamp the signed-in user
# ---------------------------------------------------------------------------


def test_create_recipe_sets_owner_to_caller(client, db_session, auth_enabled):
    user = _make_user(db_session, "brewer-a")
    resp = client.post(
        "/recipes", json=_recipe_body(), headers=_auth(client, "brewer-a")
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["owner_id"] == user.id
    assert body["owner"]["username"] == "brewer-a"
    assert _row(db_session, Recipes, body["id"]).owner_id == user.id


def test_create_recipe_leaves_owner_null_with_auth_off(client, db_session):
    """The dev/test configuration: no signed-in user, so nothing to record.

    This is the suite default, so it also stands for every other test in the
    repo that creates a recipe -- none of them acquired an owner.
    """
    assert config.settings.AUTH_ENABLED is False
    resp = client.post("/recipes", json=_recipe_body("Unowned IPA"))
    assert resp.status_code == 201, resp.text
    assert resp.json()["owner_id"] is None
    assert resp.json()["owner"] is None


def test_clone_belongs_to_the_cloner_not_the_original_owner(
    client, db_session, auth_enabled
):
    """The regression test for the trap in ``_column_values``.

    ``clone_recipe`` copies every mapped column it is not told to skip, so a
    newly added column is inherited **by default**. Without ``owner_id`` in
    ``_CLONE_SKIPPED_RECIPE_COLUMNS`` this passes B's clone straight to A,
    with nothing in the response to show it happened.
    """
    author = _make_user(db_session, "author")
    _make_user(db_session, "cloner")

    created = client.post(
        "/recipes", json=_recipe_body("Shared IPA"), headers=_auth(client, "author")
    ).json()
    assert created["owner_id"] == author.id

    resp = client.post(
        f"/recipes/{created['id']}/clone", headers=_auth(client, "cloner")
    )
    assert resp.status_code == 201, resp.text
    clone = resp.json()

    assert clone["owner"]["username"] == "cloner"
    assert clone["id"] != created["id"]
    # And the original did not move.
    assert _row(db_session, Recipes, created["id"]).owner_id == author.id


def test_create_batch_owns_both_the_batch_and_its_recipe_snapshot(
    client, db_session, auth_enabled
):
    """``POST /batches`` writes two rows, and both of them need the owner.

    The ``is_batch`` copy is why live's "70 recipes" is 36 recipes and 34
    snapshots. Leaving the copy unowned would show an "Unassigned" recipe
    behind a batch that has an owner.
    """
    author = _make_user(db_session, "recipe-author")
    brewer = _make_user(db_session, "batch-brewer")

    recipe = client.post(
        "/recipes",
        json=_recipe_body("Batch Source"),
        headers=_auth(client, "recipe-author"),
    ).json()

    resp = client.post(
        "/batches",
        json=_batch_body(recipe["id"], "Batch 1", 1),
        headers=_auth(client, "batch-brewer"),
    )
    assert resp.status_code == 201, resp.text
    batch = resp.json()

    assert batch["owner_id"] == brewer.id
    assert batch["owner"]["username"] == "batch-brewer"

    snapshot = _row(db_session, Recipes, batch["recipe_id"])
    assert snapshot.is_batch is True
    # The snapshot follows the person who brewed it, not the recipe's author.
    assert snapshot.owner_id == brewer.id
    assert _row(db_session, Recipes, recipe["id"]).owner_id == author.id


def test_create_batch_leaves_owner_null_with_auth_off(client, db_session):
    recipe = client.post("/recipes", json=_recipe_body("Anon Source")).json()
    resp = client.post(
        "/batches",
        json=_batch_body(recipe["id"], "Anon Batch", 1),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["owner_id"] is None
    assert _row(db_session, Recipes, resp.json()["recipe_id"]).owner_id is None


# ---------------------------------------------------------------------------
# 2. Reassignment is admin-only
# ---------------------------------------------------------------------------


def test_admin_can_reassign_a_recipe(client, db_session, auth_enabled):
    _make_user(db_session, "owner-one")
    target = _make_user(db_session, "owner-two")
    _make_user(db_session, "boss", role=UserRole.admin)

    recipe = client.post(
        "/recipes", json=_recipe_body("Moving IPA"), headers=_auth(client, "owner-one")
    ).json()

    resp = client.patch(
        f"/recipes/{recipe['id']}/owner",
        json={"owner_id": target.id},
        headers=_auth(client, "boss"),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["owner"]["username"] == "owner-two"
    assert _row(db_session, Recipes, recipe["id"]).owner_id == target.id


def test_brewer_cannot_reassign_a_recipe(client, db_session, auth_enabled):
    owner = _make_user(db_session, "owner-one")
    other = _make_user(db_session, "owner-two")

    recipe = client.post(
        "/recipes", json=_recipe_body("Mine IPA"), headers=_auth(client, "owner-one")
    ).json()

    resp = client.patch(
        f"/recipes/{recipe['id']}/owner",
        json={"owner_id": other.id},
        headers=_auth(client, "owner-two"),
    )
    assert resp.status_code == 403, resp.text
    # And nothing moved.
    assert _row(db_session, Recipes, recipe["id"]).owner_id == owner.id


def test_reassigning_a_batch_moves_its_snapshot_too(client, db_session, auth_enabled):
    _make_user(db_session, "brewer-one")
    target = _make_user(db_session, "brewer-two")
    _make_user(db_session, "boss", role=UserRole.admin)

    recipe = client.post(
        "/recipes", json=_recipe_body("Src"), headers=_auth(client, "brewer-one")
    ).json()
    batch = client.post(
        "/batches",
        json=_batch_body(recipe["id"], "B", 1),
        headers=_auth(client, "brewer-one"),
    ).json()

    resp = client.patch(
        f"/batches/{batch['id']}/owner",
        json={"owner_id": target.id},
        headers=_auth(client, "boss"),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["owner"]["username"] == "brewer-two"

    assert _row(db_session, Batches, batch["id"]).owner_id == target.id
    assert _row(db_session, Recipes, batch["recipe_id"]).owner_id == target.id
    # The recipe the snapshot was taken from is a different thing and stays put.
    assert _row(db_session, Recipes, recipe["id"]).owner_id != target.id


def test_brewer_cannot_reassign_a_batch(client, db_session, auth_enabled):
    _make_user(db_session, "brewer-one")
    other = _make_user(db_session, "brewer-two")

    recipe = client.post(
        "/recipes", json=_recipe_body("Src2"), headers=_auth(client, "brewer-one")
    ).json()
    batch = client.post(
        "/batches",
        json=_batch_body(recipe["id"], "B2", 1),
        headers=_auth(client, "brewer-one"),
    ).json()

    resp = client.patch(
        f"/batches/{batch['id']}/owner",
        json={"owner_id": other.id},
        headers=_auth(client, "brewer-two"),
    )
    assert resp.status_code == 403, resp.text


def test_reassigning_to_an_unknown_user_is_404_not_a_db_error(
    client, db_session, auth_enabled
):
    """Without the explicit check this reaches the FK and surfaces as a 409
    about "existing data", which is both wrong and unhelpful."""
    _make_user(db_session, "boss", role=UserRole.admin)
    recipe = client.post(
        "/recipes", json=_recipe_body("Orphan"), headers=_auth(client, "boss")
    ).json()

    resp = client.patch(
        f"/recipes/{recipe['id']}/owner",
        json={"owner_id": 999999},
        headers=_auth(client, "boss"),
    )
    assert resp.status_code == 404, resp.text
    assert "999999" in resp.json()["detail"]


def test_owner_can_be_cleared(client, db_session, auth_enabled):
    """``null`` un-owns a row -- the way back from a mistaken assignment."""
    admin = _make_user(db_session, "boss", role=UserRole.admin)
    recipe = client.post(
        "/recipes", json=_recipe_body("Clearable"), headers=_auth(client, "boss")
    ).json()
    assert recipe["owner_id"] == admin.id

    resp = client.patch(
        f"/recipes/{recipe['id']}/owner",
        json={"owner_id": None},
        headers=_auth(client, "boss"),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["owner_id"] is None
    assert resp.json()["owner"] is None


def test_owner_is_not_settable_through_the_create_body(
    client, db_session, auth_enabled
):
    """``owner_id`` is response-only. A client that posts one is refused by
    name (#430; it used to be ignored), and a create without it is the
    caller's."""
    caller = _make_user(db_session, "brewer-a")
    victim = _make_user(db_session, "brewer-b")

    body = _recipe_body("Forged")
    forged = client.post(
        "/recipes",
        json={**body, "owner_id": victim.id},
        headers=_auth(client, "brewer-a"),
    )
    assert forged.status_code == 422, forged.text
    assert [e["loc"] for e in forged.json()["detail"]] == [["body", "owner_id"]]

    resp = client.post("/recipes", json=body, headers=_auth(client, "brewer-a"))

    assert resp.status_code == 201, resp.text
    assert resp.json()["owner_id"] == caller.id


# ---------------------------------------------------------------------------
# 3. Deleting a user who owns things
# ---------------------------------------------------------------------------


def test_deleting_a_user_who_owns_rows_is_refused_with_the_counts(
    client, db_session, auth_enabled
):
    owner = _make_user(db_session, "has-data")
    _make_user(db_session, "boss", role=UserRole.admin)

    recipe = client.post(
        "/recipes", json=_recipe_body("Theirs"), headers=_auth(client, "has-data")
    ).json()
    client.post(
        "/batches",
        json=_batch_body(recipe["id"], "Theirs 1", 1),
        headers=_auth(client, "has-data"),
    )

    resp = client.delete(f"/users/{owner.id}", headers=_auth(client, "boss"))
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    # The counts are in the sentence: 2 recipes (the recipe and its snapshot)
    # and 1 batch, named so the admin knows what is in the way.
    assert "2 recipes" in detail
    assert "1 batch" in detail
    assert "deactivate" in detail.lower()
    # Still there.
    assert _row(db_session, Users, owner.id) is not None


def test_deleting_a_user_who_owns_nothing_still_works(
    client, db_session, auth_enabled
):
    spare = _make_user(db_session, "no-data")
    _make_user(db_session, "boss", role=UserRole.admin)

    resp = client.delete(f"/users/{spare.id}", headers=_auth(client, "boss"))
    assert resp.status_code in (200, 204), resp.text
    assert _row(db_session, Users, spare.id) is None


def test_deactivating_a_user_who_owns_rows_is_allowed(
    client, db_session, auth_enabled
):
    """Deactivate is the normal action, and owning data must not block it."""
    owner = _make_user(db_session, "has-data")
    _make_user(db_session, "boss", role=UserRole.admin)
    client.post(
        "/recipes", json=_recipe_body("Theirs"), headers=_auth(client, "has-data")
    )

    resp = client.put(
        f"/users/{owner.id}",
        json={"is_active": False},
        headers=_auth(client, "boss"),
    )
    assert resp.status_code == 200, resp.text
    assert _row(db_session, Users, owner.id).is_active is False


# ---------------------------------------------------------------------------
# 4. Adopting the rows that predate the column
# ---------------------------------------------------------------------------


def test_adopt_unowned_assigns_exactly_the_unowned_rows(
    client, db_session, auth_enabled
):
    """The live step, in miniature: some rows have an owner, some do not."""
    keeper = _make_user(db_session, "keeper")
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)

    # Two rows that already belong to somebody.
    owned = client.post(
        "/recipes", json=_recipe_body("Already Owned"), headers=_auth(client, "keeper")
    ).json()
    client.post(
        "/batches",
        json=_batch_body(owned["id"], "Owned Batch", 1),
        headers=_auth(client, "keeper"),
    )

    # Two rows written straight to the database with no owner, standing in for
    # everything that predates the column.
    legacy_recipe = Recipes(name="Legacy Recipe", is_batch=False)
    db_session.add(legacy_recipe)
    db_session.commit()
    db_session.refresh(legacy_recipe)
    legacy_batch = Batches(
        batch_name="Legacy Batch",
        batch_number=99,
        batch_size=20.0,
        brewer="Alice",
        brew_date=date(2021, 5, 1),
        recipe_id=legacy_recipe.id,
        status="planning",
    )
    db_session.add(legacy_batch)
    db_session.commit()
    db_session.refresh(legacy_batch)

    resp = client.post(
        f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss")
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"recipes": 1, "batches": 1}

    assert _row(db_session, Recipes, legacy_recipe.id).owner_id == adopter.id
    assert _row(db_session, Batches, legacy_batch.id).owner_id == adopter.id
    # The rows that already had an owner were not touched.
    assert _row(db_session, Recipes, owned["id"]).owner_id == keeper.id


def test_adopt_unowned_does_not_touch_updated_at(client, db_session, auth_enabled):
    """Adopting a row is bookkeeping, not an edit anybody made.

    ``batches.updated_at`` is ``onupdate=datetime.now`` and SQLAlchemy fires
    that on a bulk ``Query.update()`` too, so the first version of the
    backfill stamped all 34 of live's batches as modified today while
    claiming to change one column -- a "last updated: today" on a beer
    brewed in 2021. Found by the ``tools/db_snapshot.sh`` diff on the
    preview, which is why this test exists at all.
    """
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)

    legacy_recipe = Recipes(name="Legacy", is_batch=False)
    db_session.add(legacy_recipe)
    db_session.commit()
    db_session.refresh(legacy_recipe)
    stamp = datetime(2021, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    legacy_batch = Batches(
        batch_name="Legacy Batch",
        batch_number=99,
        batch_size=20.0,
        brewer="Alice",
        brew_date=date(2021, 5, 1),
        recipe_id=legacy_recipe.id,
        status="planning",
        created_at=stamp,
        updated_at=stamp,
    )
    db_session.add(legacy_batch)
    db_session.commit()
    db_session.refresh(legacy_batch)

    resp = client.post(
        f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss")
    )
    assert resp.status_code == 200, resp.text

    row = _row(db_session, Batches, legacy_batch.id)
    assert row.owner_id == adopter.id
    assert row.updated_at == stamp, "adoption must not look like an edit"


def test_adopt_unowned_is_idempotent(client, db_session, auth_enabled):
    """An admin may run this twice. The second run must be a no-op, not a move."""
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)
    legacy = Recipes(name="Legacy", is_batch=False)
    db_session.add(legacy)
    db_session.commit()

    first = client.post(
        f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss")
    )
    assert first.json()["recipes"] == 1

    second = client.post(
        f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss")
    )
    assert second.status_code == 200, second.text
    assert second.json() == {"recipes": 0, "batches": 0}


def test_adopt_unowned_is_admin_only(client, db_session, auth_enabled):
    plain = _make_user(db_session, "plain")
    resp = client.post(
        f"/users/{plain.id}/adopt-unowned", headers=_auth(client, "plain")
    )
    assert resp.status_code == 403, resp.text


def test_adopt_unowned_onto_an_unknown_user_is_404(client, db_session, auth_enabled):
    _make_user(db_session, "boss", role=UserRole.admin)
    resp = client.post("/users/999999/adopt-unowned", headers=_auth(client, "boss"))
    assert resp.status_code == 404, resp.text


# ---------------------------------------------------------------------------
# 5. What the pages read
# ---------------------------------------------------------------------------


def test_owner_is_served_by_name_because_a_brewer_cannot_look_an_id_up(
    client, db_session, auth_enabled
):
    """#436 made ``GET /users/`` admin-only, which is the whole reason the
    owner is embedded rather than left as an id for the client to resolve."""
    _make_user(db_session, "ann", role=UserRole.brewer)
    ann = _row(db_session, Users, _make_user(db_session, "bob").id)

    recipe = client.post(
        "/recipes", json=_recipe_body("Readable"), headers=_auth(client, "ann")
    ).json()

    # A brewer really cannot list users...
    assert client.get("/users", headers=_auth(client, "bob")).status_code == 403
    # ...so the name has to come with the recipe.
    detail = client.get(f"/recipes/{recipe['id']}", headers=_auth(client, "bob"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["owner"]["username"] == "ann"
    assert detail.json()["owner"]["full_name"]
    assert ann is not None


def test_owner_appears_in_the_recipe_and_batch_lists(client, db_session, auth_enabled):
    user = _make_user(db_session, "lister")
    recipe = client.post(
        "/recipes", json=_recipe_body("Listed"), headers=_auth(client, "lister")
    ).json()
    client.post(
        "/batches",
        json=_batch_body(recipe["id"], "Listed Batch", 1),
        headers=_auth(client, "lister"),
    )

    recipes = client.get("/recipes", headers=_auth(client, "lister")).json()
    assert any(r["owner"] and r["owner"]["id"] == user.id for r in recipes)

    batches = client.get("/batches", headers=_auth(client, "lister")).json()
    assert batches
    assert all(b["owner"]["username"] == "lister" for b in batches)


def test_owner_payload_carries_no_email_or_role(client, db_session, auth_enabled):
    """A label on somebody else's recipe should not leak the install's roster."""
    _make_user(db_session, "ann")
    recipe = client.post(
        "/recipes", json=_recipe_body("Minimal"), headers=_auth(client, "ann")
    ).json()
    assert set(recipe["owner"]) == {"id", "username", "full_name"}
