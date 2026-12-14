"""Equipment, mash, water and fermentation profiles belong to somebody (#447).

The owner's decision on #447 (11 Dec 2026): the four profile tables get the
owner #444 gave recipes and batches, the same shape, and nothing else does --
inventory and the stock ledgers stay the install's.

Harness as in ``test_recipe_batch_owner.py``: the suite runs with
``AUTH_ENABLED=false``, which is the case where the owner stays NULL, and the
``auth_enabled`` fixture turns it on for the tests that need a signed-in user.
"""

from datetime import datetime, timezone

import pytest

import config
import Database.Models as models
from auth import get_password_hash
from database import Base
from Database.Models.users import Users, UserRole
from modules.brewfather_importer import import_brewfather_export
from modules.ownership import OWNED_TABLES, PROFILE_TABLES

PASSWORD = "pw-123456789"

# (create path, body, PATCH-owner path template, model)
PROFILES = {
    "equipment": ("/equipment-profiles", {"name": "Kettle 70 L"}, models.EquipmentProfiles),
    "mash": ("/mash", {"name": "Single infusion 66"}, models.MashProfiles),
    "water": (
        "/water-profiles",
        {"name": "Tap", "profile_type": "source"},
        models.WaterProfiles,
    ),
    "fermentation": (
        "/fermentation-profiles",
        {"name": "Clean ale 19"},
        models.FermentationProfiles,
    ),
}


@pytest.fixture
def auth_enabled(monkeypatch):
    """Enable the router-level auth guards for the duration of a test."""
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    yield


def _make_user(db_session, username, role=UserRole.brewer):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(PASSWORD),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth(client, username):
    resp = client.post("/auth/token", data={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _row(db_session, model, row_id):
    db_session.expire_all()
    return db_session.query(model).filter(model.id == row_id).first()


def _create(client, kind, headers=None, **overrides):
    path, body, _model = PROFILES[kind]
    resp = client.post(path, json={**body, **overrides}, headers=headers or {})
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# 1. The schema: six owned tables, and only six
# ---------------------------------------------------------------------------


def test_exactly_the_six_owned_tables_carry_an_owner():
    """Inventory and the ledgers do not get one (#447), and nothing else does
    by accident: a new ``owner_id`` has to be added to ``OWNED_TABLES`` too,
    or deleting its owner would surface as a database error instead of the
    409 that names what is in the way."""
    with_owner = {
        table.name
        for table in Base.metadata.tables.values()
        if "owner_id" in table.columns
    }
    assert with_owner == {t.model.__tablename__ for t in OWNED_TABLES}
    assert with_owner == {
        "recipes",
        "batches",
        "equipment",
        "mash",
        "water",
        "fermentation_profiles",
    }


@pytest.mark.parametrize("table", PROFILE_TABLES, ids=lambda t: t.key)
def test_a_profile_owner_has_the_shape_444_gave_recipes(table):
    column = table.model.__table__.columns["owner_id"]
    assert column.nullable is True
    assert column.index is True
    assert column.server_default is None
    (fk,) = column.foreign_keys
    assert fk.target_fullname == "user.id"
    assert fk.ondelete == "RESTRICT"


# ---------------------------------------------------------------------------
# 2. Create paths stamp the signed-in user
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", PROFILES)
def test_create_sets_owner_to_caller(client, db_session, auth_enabled, kind):
    user = _make_user(db_session, "brewer-a")
    body = _create(client, kind, headers=_auth(client, "brewer-a"))
    assert body["owner_id"] == user.id
    assert body["owner"] == {
        "id": user.id,
        "username": "brewer-a",
        "full_name": "brewer-a",
    }
    assert _row(db_session, PROFILES[kind][2], body["id"]).owner_id == user.id


@pytest.mark.parametrize("kind", PROFILES)
def test_create_leaves_owner_null_with_auth_off(client, kind):
    assert config.settings.AUTH_ENABLED is False
    body = _create(client, kind)
    assert body["owner_id"] is None
    assert body["owner"] is None


@pytest.mark.parametrize("kind", PROFILES)
def test_a_posted_owner_is_refused_not_obeyed(client, db_session, auth_enabled, kind):
    """The owner comes from the token, never the body."""
    _make_user(db_session, "brewer-a")
    other = _make_user(db_session, "brewer-b")
    path, body, _model = PROFILES[kind]
    resp = client.post(
        path, json={**body, "owner_id": other.id}, headers=_auth(client, "brewer-a")
    )
    assert resp.status_code == 422, resp.text


def test_mash_from_template_belongs_to_caller(client, db_session, auth_enabled):
    user = _make_user(db_session, "brewer-a")
    resp = client.post(
        "/mash/from-template/single_infusion", headers=_auth(client, "brewer-a")
    )
    assert resp.status_code == 201, resp.text
    row = _row(db_session, models.MashProfiles, int(resp.json()["id"]))
    assert row.owner_id == user.id


def test_a_duplicated_water_profile_belongs_to_whoever_duplicated_it(
    client, db_session, auth_enabled
):
    """The rule #444 set for cloning a recipe."""
    _make_user(db_session, "ann")
    bob = _make_user(db_session, "bob")
    original = _create(client, "water", headers=_auth(client, "ann"))

    resp = client.post(
        f"/water-profiles/{original['id']}/duplicate", headers=_auth(client, "bob")
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["owner_id"] == bob.id
    assert resp.json()["owner"]["username"] == "bob"


# ---------------------------------------------------------------------------
# 3. Recorded, not enforced: nobody loses access to a profile
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", PROFILES)
def test_another_brewer_still_lists_and_edits_the_profile(
    client, db_session, auth_enabled, kind
):
    """Not a visibility change (#447). The owner is a label."""
    _make_user(db_session, "ann")
    _make_user(db_session, "bob")
    created = _create(client, kind, headers=_auth(client, "ann"))
    path = PROFILES[kind][0]
    bob = _auth(client, "bob")

    listed = client.get(path, headers=bob)
    assert listed.status_code == 200, listed.text
    mine = [p for p in listed.json() if p["id"] == created["id"]]
    assert mine and mine[0]["owner"]["username"] == "ann"

    detail = client.get(f"{path}/{created['id']}", headers=bob)
    assert detail.status_code == 200, detail.text
    assert detail.json()["owner"]["username"] == "ann"

    edited = client.put(
        f"{path}/{created['id']}", json={"name": "Renamed by Bob"}, headers=bob
    )
    assert edited.status_code == 200, edited.text
    # Editing it did not take it over.
    assert _row(db_session, PROFILES[kind][2], created["id"]).owner.username == "ann"


def test_the_owner_payload_carries_no_email_or_role(client, db_session, auth_enabled):
    _make_user(db_session, "ann")
    body = _create(client, "equipment", headers=_auth(client, "ann"))
    assert set(body["owner"]) == {"id", "username", "full_name"}


def test_an_owned_water_profile_is_deleted_with_no_body(
    client, db_session, auth_enabled
):
    """``DELETE /water-profiles/{id}`` answers 204 with no body (#233). It
    used to answer with the row it had just deleted, owner included."""
    _make_user(db_session, "ann")
    created = _create(client, "water", headers=_auth(client, "ann"))
    resp = client.delete(
        f"/water-profiles/{created['id']}", headers=_auth(client, "ann")
    )
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    gone = client.get(f"/water-profiles/{created['id']}", headers=_auth(client, "ann"))
    assert gone.status_code == 404


# ---------------------------------------------------------------------------
# 4. Reassigning: PATCH /<profile>/{id}/owner, admin only
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", PROFILES)
def test_an_admin_reassigns_and_unowns_a_profile(client, db_session, auth_enabled, kind):
    _make_user(db_session, "ann")
    bob = _make_user(db_session, "bob")
    _make_user(db_session, "boss", role=UserRole.admin)
    created = _create(client, kind, headers=_auth(client, "ann"))
    url = f"{PROFILES[kind][0]}/{created['id']}/owner"
    boss = _auth(client, "boss")

    moved = client.patch(url, json={"owner_id": bob.id}, headers=boss)
    assert moved.status_code == 200, moved.text
    assert moved.json()["owner"]["username"] == "bob"
    assert _row(db_session, PROFILES[kind][2], created["id"]).owner_id == bob.id

    unowned = client.patch(url, json={"owner_id": None}, headers=boss)
    assert unowned.status_code == 200, unowned.text
    assert unowned.json()["owner_id"] is None
    assert unowned.json()["owner"] is None


@pytest.mark.parametrize("kind", PROFILES)
def test_a_brewer_cannot_reassign_a_profile(client, db_session, auth_enabled, kind):
    ann = _make_user(db_session, "ann")
    bob = _make_user(db_session, "bob")
    created = _create(client, kind, headers=_auth(client, "ann"))
    resp = client.patch(
        f"{PROFILES[kind][0]}/{created['id']}/owner",
        json={"owner_id": bob.id},
        headers=_auth(client, "ann"),
    )
    assert resp.status_code == 403, resp.text
    assert _row(db_session, PROFILES[kind][2], created["id"]).owner_id == ann.id


@pytest.mark.parametrize("kind", PROFILES)
def test_reassigning_to_an_unknown_user_or_profile_is_404(
    client, db_session, auth_enabled, kind
):
    _make_user(db_session, "boss", role=UserRole.admin)
    boss = _auth(client, "boss")
    created = _create(client, kind, headers=boss)
    path = PROFILES[kind][0]

    no_user = client.patch(
        f"{path}/{created['id']}/owner", json={"owner_id": 999999}, headers=boss
    )
    assert no_user.status_code == 404, no_user.text
    assert "No user" in no_user.json()["detail"]

    no_profile = client.patch(f"{path}/999999/owner", json={"owner_id": None}, headers=boss)
    assert no_profile.status_code == 404, no_profile.text


# ---------------------------------------------------------------------------
# 5. Deleting a user who owns a profile
# ---------------------------------------------------------------------------


def test_deleting_a_user_who_owns_profiles_is_refused_with_the_counts(
    client, db_session, auth_enabled
):
    owner = _make_user(db_session, "has-kit")
    _make_user(db_session, "boss", role=UserRole.admin)
    headers = _auth(client, "has-kit")
    _create(client, "equipment", headers=headers)
    _create(client, "water", headers=headers)
    _create(client, "water", headers=headers, name="Tap 2")

    resp = client.delete(f"/users/{owner.id}", headers=_auth(client, "boss"))
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert "1 equipment profile and 2 water profiles" in detail
    assert "recipe" not in detail
    assert "deactivate" in detail.lower()
    assert _row(db_session, Users, owner.id) is not None


def test_the_refusal_names_records_and_profiles_together(
    client, db_session, auth_enabled
):
    owner = _make_user(db_session, "has-both")
    _make_user(db_session, "boss", role=UserRole.admin)
    headers = _auth(client, "has-both")
    client.post(
        "/recipes",
        json={"name": "Theirs", "type": "All Grain", "batch_size": 20.0},
        headers=headers,
    )
    _create(client, "mash", headers=headers)
    _create(client, "fermentation", headers=headers)

    resp = client.delete(f"/users/{owner.id}", headers=_auth(client, "boss"))
    assert resp.status_code == 409, resp.text
    assert (
        "1 recipe, 1 mash profile and 1 fermentation profile" in resp.json()["detail"]
    )


def test_once_the_profiles_are_reassigned_the_delete_goes_through(
    client, db_session, auth_enabled
):
    owner = _make_user(db_session, "leaving")
    keeper = _make_user(db_session, "keeper")
    _make_user(db_session, "boss", role=UserRole.admin)
    created = _create(client, "equipment", headers=_auth(client, "leaving"))
    boss = _auth(client, "boss")

    assert client.delete(f"/users/{owner.id}", headers=boss).status_code == 409
    client.patch(
        f"/equipment-profiles/{created['id']}/owner", json={"owner_id": keeper.id}, headers=boss
    )
    resp = client.delete(f"/users/{owner.id}", headers=boss)
    assert resp.status_code in (200, 204), resp.text
    assert _row(db_session, models.EquipmentProfiles, created["id"]).owner_id == keeper.id


# ---------------------------------------------------------------------------
# 6. Adopting the profiles that predate the column
# ---------------------------------------------------------------------------


def _legacy_profiles(db_session):
    """One unowned row per table, written straight to the database, standing
    in for everything that predates ``0086``. Water and fermentation carry an
    old ``updated_at`` so adoption can be seen not to move it."""
    stamp = datetime(2021, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    rows = {
        "equipment_profiles": models.EquipmentProfiles(name="Legacy pot"),
        "mash_profiles": models.MashProfiles(name="Legacy mash"),
        "water_profiles": models.WaterProfiles(
            name="Legacy water", profile_type="source", updated_at=stamp
        ),
        "fermentation_profiles": models.FermentationProfiles(
            name="Legacy ferm", updated_at=stamp
        ),
    }
    db_session.add_all(rows.values())
    db_session.commit()
    return {key: row.id for key, row in rows.items()}, stamp


def _unowned_counts(db_session):
    db_session.expire_all()
    return {
        t.key: db_session.query(t.model).filter(t.model.owner_id.is_(None)).count()
        for t in PROFILE_TABLES
    }


def test_adopt_unowned_profiles_assigns_exactly_the_unowned_rows(
    client, db_session, auth_enabled
):
    _make_user(db_session, "keeper")
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)
    owned = _create(client, "equipment", headers=_auth(client, "keeper"))
    legacy, _stamp = _legacy_profiles(db_session)
    # The suite's database also carries the seeded default water profile(s),
    # which are unowned too and are adopted with the rest.
    unowned = _unowned_counts(db_session)
    assert unowned["equipment_profiles"] == 1
    assert unowned["water_profiles"] >= 1

    resp = client.post(
        f"/users/{adopter.id}/adopt-unowned-profiles", headers=_auth(client, "boss")
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == unowned
    assert set(_unowned_counts(db_session).values()) == {0}
    by_key = {t.key: t.model for t in PROFILE_TABLES}
    for key, row_id in legacy.items():
        assert _row(db_session, by_key[key], row_id).owner_id == adopter.id, key
    # The one that already had an owner was not touched.
    assert _row(db_session, models.EquipmentProfiles, owned["id"]).owner.username == "keeper"


def test_adopt_unowned_profiles_does_not_touch_updated_at(
    client, db_session, auth_enabled
):
    """Bookkeeping, not an edit -- the lesson #444 learnt on batches."""
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)
    legacy, stamp = _legacy_profiles(db_session)

    resp = client.post(
        f"/users/{adopter.id}/adopt-unowned-profiles", headers=_auth(client, "boss")
    )
    assert resp.status_code == 200, resp.text

    water = _row(db_session, models.WaterProfiles, legacy["water_profiles"])
    ferm = _row(
        db_session, models.FermentationProfiles, legacy["fermentation_profiles"]
    )
    assert water.owner_id == adopter.id and ferm.owner_id == adopter.id
    assert water.updated_at == stamp
    assert ferm.updated_at == stamp


def test_adopt_unowned_profiles_is_idempotent(client, db_session, auth_enabled):
    adopter = _make_user(db_session, "adopter")
    other = _make_user(db_session, "other")
    _make_user(db_session, "boss", role=UserRole.admin)
    _legacy_profiles(db_session)
    boss = _auth(client, "boss")

    unowned = _unowned_counts(db_session)
    first = client.post(f"/users/{adopter.id}/adopt-unowned-profiles", headers=boss)
    assert first.json() == unowned
    # A second run -- even onto somebody else -- moves nothing.
    second = client.post(f"/users/{other.id}/adopt-unowned-profiles", headers=boss)
    assert second.status_code == 200, second.text
    assert set(second.json().values()) == {0}


def test_adopt_unowned_profiles_is_admin_only_and_404s_an_unknown_user(
    client, db_session, auth_enabled
):
    plain = _make_user(db_session, "plain")
    _make_user(db_session, "boss", role=UserRole.admin)
    refused = client.post(
        f"/users/{plain.id}/adopt-unowned-profiles", headers=_auth(client, "plain")
    )
    assert refused.status_code == 403, refused.text
    missing = client.post(
        "/users/999999/adopt-unowned-profiles", headers=_auth(client, "boss")
    )
    assert missing.status_code == 404, missing.text


def test_adopt_unowned_still_means_recipes_and_batches_only(
    client, db_session, auth_enabled
):
    """The users page tells the admin ``adopt-unowned`` assigns "recipes and
    batches" and shows those two counts, so it must not start taking profiles
    as well."""
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)
    legacy, _stamp = _legacy_profiles(db_session)

    resp = client.post(
        f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss")
    )
    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"recipes", "batches"}
    assert _row(
        db_session, models.EquipmentProfiles, legacy["equipment_profiles"]
    ).owner_id is None


def test_adopting_recipes_does_not_touch_recipes_updated_at(
    client, db_session, auth_enabled
):
    """``recipes.updated_at`` arrived with ``0081`` (after #444), with an
    ``onupdate`` that a bulk update fires. The shared adoption step now holds
    every ``updated_at`` still, recipes' included."""
    adopter = _make_user(db_session, "adopter")
    _make_user(db_session, "boss", role=UserRole.admin)
    stamp = datetime(2021, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    legacy = models.Recipes(name="Legacy", is_batch=False, updated_at=stamp)
    db_session.add(legacy)
    db_session.commit()

    client.post(f"/users/{adopter.id}/adopt-unowned", headers=_auth(client, "boss"))
    row = _row(db_session, models.Recipes, legacy.id)
    assert row.owner_id == adopter.id
    assert row.updated_at == stamp


# ---------------------------------------------------------------------------
# 7. The Brewfather import
# ---------------------------------------------------------------------------


def _export(name="Imported IPA"):
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "recipes": [
                {
                    "_id": "r-1",
                    "name": name,
                    "type": "All Grain",
                    "batchSize": 20,
                    "equipment": {"name": "Import Rig 40L", "mashTunVolume": 40},
                    "mash": {
                        "name": "Import mash",
                        "steps": [{"type": "Infusion", "stepTime": 60, "stepTemp": 66}],
                    },
                    "fermentation": {
                        "name": "Import ferm",
                        "steps": [{"type": "Primary", "stepTemp": 19, "stepTime": 14}],
                    },
                    "water": {"source": {"name": "Import tap", "calcium": 40}},
                }
            ]
        },
    }


def _imported_profiles(db_session, recipe):
    return (
        db_session.query(models.EquipmentProfiles).filter_by(id=recipe.equipment_id).one(),
        db_session.query(models.MashProfiles).filter_by(name="Import mash").one(),
        db_session.query(models.FermentationProfiles).filter_by(name="Import ferm").one(),
        db_session.query(models.WaterProfiles).filter_by(recipe_id=recipe.id).one(),
    )


def test_profiles_an_import_creates_belong_to_the_importer(db_session):
    user = _make_user(db_session, "importer")
    import_brewfather_export(db_session, _export(), owner_id=user.id)
    db_session.commit()

    recipe = db_session.query(models.Recipes).filter_by(name="Imported IPA").one()
    assert recipe.owner_id == user.id
    for profile in _imported_profiles(db_session, recipe):
        assert profile.owner_id == user.id, type(profile).__name__


def test_an_import_without_a_user_leaves_its_profiles_unowned(db_session):
    import_brewfather_export(db_session, _export(), owner_id=None)
    db_session.commit()
    recipe = db_session.query(models.Recipes).filter_by(name="Imported IPA").one()
    for profile in _imported_profiles(db_session, recipe):
        assert profile.owner_id is None, type(profile).__name__


def test_a_profile_an_import_reuses_keeps_its_owner(db_session):
    """Recognising somebody's kettle in an export does not make it yours."""
    first = _make_user(db_session, "first")
    second = _make_user(db_session, "second")
    import_brewfather_export(db_session, _export("First IPA"), owner_id=first.id)
    db_session.commit()
    import_brewfather_export(db_session, _export("Second IPA"), owner_id=second.id)
    db_session.commit()

    again = db_session.query(models.Recipes).filter_by(name="Second IPA").one()
    assert again.owner_id == second.id
    equipment, mash, ferm, _water = _imported_profiles(db_session, again)
    # Value-matched and reused (#451, #137), so still the first importer's.
    assert equipment.owner_id == first.id
    assert mash.owner_id == first.id
    assert ferm.owner_id == first.id
