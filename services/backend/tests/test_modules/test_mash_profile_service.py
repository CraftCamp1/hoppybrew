"""The mash profile service, called directly: no ``TestClient`` (#305).

``test_mash_profiles.py`` and ``test_profile_owner.py`` prove the ``/mash``
routes still answer the same; these pin the service functions themselves: the
templates, the unique-name rule and its two refusals, delete, the steps, and
that a refusal is raised before anything is written.
"""

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

import Database.Models as models
import Database.Schemas as schemas
from modules import mash_profile_service as svc
from modules.mash_profile_service import (
    MashProfileError,
    MashProfileInUse,
    MashProfileNameConflict,
    MashProfileNameRequired,
    MashProfileNameTaken,
    MashProfileNotFound,
    MashStepNotFound,
    MashTemplateNotFound,
)


def _profile(db, name="Svc Mash", **fields):
    return svc.create_profile(db, schemas.MashProfileBase(name=name, **fields))


def _step(db, profile_id, name="Rest", **fields):
    return svc.create_step(db, profile_id, schemas.MashStepBase(name=name, **fields))


def _user(db, username="mash-owner"):
    user = models.Users(
        username=username, email=f"{username}@example.com", hashed_password="x"
    )
    db.add(user)
    db.commit()
    return user


def _fail_next_commit(monkeypatch, db):
    """Make the next ``db.commit()`` fail the way a unique constraint does."""
    real_commit = db.commit
    rollbacks = []
    real_rollback = db.rollback

    def commit():
        monkeypatch.setattr(db, "commit", real_commit)
        raise IntegrityError("stmt", {}, ValueError("uq_mash_name"))

    def rollback():
        rollbacks.append(True)
        real_rollback()

    monkeypatch.setattr(db, "commit", commit)
    monkeypatch.setattr(db, "rollback", rollback)
    return rollbacks


# --------------------------------------------------------------------------
# Not found
# --------------------------------------------------------------------------


def test_not_found_errors_carry_the_old_detail(db_session):
    profile_calls = (
        lambda: svc.get_profile(db_session, 999999),
        lambda: svc.update_profile(
            db_session, 999999, schemas.MashProfileBase(name="x")),
        lambda: svc.delete_profile(db_session, 999999),
        lambda: svc.list_steps(db_session, 999999),
        lambda: svc.create_step(db_session, 999999, schemas.MashStepBase(name="x")),
    )
    for call in profile_calls:
        with pytest.raises(MashProfileNotFound) as exc:
            call()
        assert exc.value.detail == "Mash profile not found"

    step_calls = (
        lambda: svc.get_step(db_session, 999999),
        lambda: svc.update_step(db_session, 999999, schemas.MashStepBase(name="x")),
        lambda: svc.delete_step(db_session, 999999),
    )
    for call in step_calls:
        with pytest.raises(MashStepNotFound) as exc:
            call()
        assert exc.value.detail == "Mash step not found"

    with pytest.raises(MashTemplateNotFound) as exc:
        svc.get_template("no_such_template")
    assert exc.value.detail == "Template 'no_such_template' not found"
    assert isinstance(exc.value, MashProfileError)

    # A step for a profile that does not exist is refused before it is written.
    assert db_session.query(models.MashStep).count() == 0


# --------------------------------------------------------------------------
# Templates
# --------------------------------------------------------------------------


def test_templates_have_unique_ids_and_fit_the_response_schema():
    ids = [t["id"] for t in svc.MASH_TEMPLATES]
    assert len(ids) == len(set(ids)) == 5
    for template in svc.MASH_TEMPLATES:
        parsed = schemas.MashTemplate(**template)
        assert parsed.steps, template["id"]
        assert svc.get_template(template["id"]) is template


def test_create_from_template_writes_the_profile_and_its_steps(db_session):
    owner = _user(db_session)

    profile, template = svc.create_from_template(
        db_session, "decoction", owner_id=owner.id
    )

    assert template["id"] == "decoction"
    assert profile.name == "Traditional Decoction"
    assert profile.owner_id == owner.id
    assert profile.version == 1
    assert (profile.grain_temp, profile.tun_temp, profile.sparge_temp, profile.ph) == (
        20, 20, 76, 5.4,
    )
    assert profile.notes.endswith("(Created from template: Traditional Decoction)")
    assert profile.display_sparge_temp == "76 °C"

    steps = svc.list_steps(db_session, profile.id)
    assert [s.name for s in steps] == [s["name"] for s in template["steps"]]
    assert [s.decoction_amt for s in steps] == [None, "30%", "30%", "30%", None]
    assert steps[0].display_step_temp == "40 °C"
    assert {s.mash_id for s in steps} == {profile.id}


def test_create_from_template_takes_a_custom_name_and_no_owner(db_session):
    profile, template = svc.create_from_template(
        db_session, "single_infusion", "House Mash"
    )

    assert profile.name == "House Mash"
    assert profile.owner_id is None
    assert template["name"] == "Single Infusion - Medium Body"
    # An empty custom name falls back to the template's.
    fallback, _ = svc.create_from_template(db_session, "single_infusion", "")
    assert fallback.name == "Single Infusion - Medium Body"


def test_create_from_template_refuses_a_taken_name_before_writing(db_session):
    _profile(db_session, name="House Mash")

    with pytest.raises(MashProfileNameTaken) as exc:
        svc.create_from_template(db_session, "step_mash", "House Mash")

    assert exc.value.detail == "Mash profile with name 'House Mash' already exists"
    assert db_session.query(models.MashProfiles).count() == 1
    assert db_session.query(models.MashStep).count() == 0


def test_create_from_template_maps_the_unique_constraint_to_a_conflict(
    db_session, monkeypatch
):
    """#611: profile and steps are one commit, and a raced name is a 409."""
    rollbacks = _fail_next_commit(monkeypatch, db_session)

    with pytest.raises(MashProfileNameConflict) as exc:
        svc.create_from_template(db_session, "step_mash", "Raced")

    assert exc.value.detail == "Mash profile with name 'Raced' already exists"
    assert isinstance(exc.value.__cause__, IntegrityError)
    assert rollbacks == [True]
    assert db_session.query(models.MashProfiles).count() == 0
    assert db_session.query(models.MashStep).count() == 0


def test_create_from_template_trims_the_custom_name(db_session):
    profile, _ = svc.create_from_template(db_session, "hochkurz", "  Crisp  ")
    assert profile.name == "Crisp"

    blank, _ = svc.create_from_template(db_session, "step_mash", "   ")
    assert blank.name == "Step Mash - Full Body"


def test_an_unknown_template_is_refused_before_the_database_is_read():
    # No session at all: the template lookup comes first.
    with pytest.raises(MashTemplateNotFound):
        svc.create_from_template(None, "nope")


# --------------------------------------------------------------------------
# Profiles
# --------------------------------------------------------------------------


def test_create_profile_stamps_the_owner_and_lists_by_name(db_session):
    owner = _user(db_session)
    svc.create_profile(db_session, schemas.MashProfileBase(name="Zulu"), owner.id)
    unowned = _profile(db_session, name="Alpha", ph=5.3, grain_temp=18.5)

    assert unowned.owner_id is None
    assert (unowned.ph, unowned.grain_temp) == (5.3, 18.5)
    listed = svc.profile_list_query(db_session).all()
    assert [(p.name, p.owner_id) for p in listed] == [
        ("Alpha", None), ("Zulu", owner.id),
    ]


def test_a_taken_name_is_refused_by_the_pre_check(db_session):
    first = _profile(db_session, name="Dup")
    other = _profile(db_session, name="Other")

    with pytest.raises(MashProfileNameTaken) as exc:
        _profile(db_session, name="Dup")
    assert exc.value.detail == "Mash profile with name 'Dup' already exists"

    with pytest.raises(MashProfileNameTaken) as exc:
        svc.update_profile(db_session, other.id, schemas.MashProfileBase(name="Dup"))
    assert exc.value.detail == "Mash profile with name 'Dup' already exists"

    assert db_session.query(models.MashProfiles).count() == 2
    assert svc.get_profile(db_session, other.id).name == "Other"
    # Keeping its own name is not a conflict.
    same = svc.update_profile(
        db_session, first.id, schemas.MashProfileBase(name="Dup", ph=5.2)
    )
    assert (same.name, same.ph) == ("Dup", 5.2)


def test_create_profile_maps_the_unique_constraint_to_a_conflict(
    db_session, monkeypatch
):
    rollbacks = _fail_next_commit(monkeypatch, db_session)

    with pytest.raises(MashProfileNameConflict) as exc:
        _profile(db_session, name="Raced")

    assert exc.value.detail == "Mash profile with name 'Raced' already exists"
    assert isinstance(exc.value.__cause__, IntegrityError)
    assert rollbacks == [True]
    assert db_session.query(models.MashProfiles).count() == 0


def test_update_profile_maps_the_unique_constraint_to_a_conflict(
    db_session, monkeypatch
):
    profile = _profile(db_session, name="Before")
    rollbacks = _fail_next_commit(monkeypatch, db_session)

    with pytest.raises(MashProfileNameConflict) as exc:
        svc.update_profile(
            db_session, profile.id, schemas.MashProfileBase(name="After")
        )

    assert exc.value.detail == "Mash profile with name 'After' already exists"
    assert rollbacks == [True]
    assert svc.get_profile(db_session, profile.id).name == "Before"


def test_update_profile_writes_only_what_was_sent(db_session):
    profile = _profile(db_session, name="Partial", sparge_temp=76, notes="keep me")

    updated = svc.update_profile(
        db_session, profile.id, schemas.MashProfileBase(sparge_temp=78)
    )

    assert (updated.name, updated.sparge_temp, updated.notes) == (
        "Partial", 78, "keep me",
    )


def test_delete_profile_takes_its_steps_and_answers_what_it_was(db_session):
    profile = _profile(db_session, name="Doomed")
    keeper = _profile(db_session, name="Keeper")
    _step(db_session, profile.id, "A")
    _step(db_session, profile.id, "B")
    kept_step = _step(db_session, keeper.id, "C")
    doomed_id = profile.id

    assert svc.delete_profile(db_session, doomed_id) == (doomed_id, "Doomed")

    with pytest.raises(MashProfileNotFound):
        svc.get_profile(db_session, doomed_id)
    assert [s.id for s in db_session.query(models.MashStep).all()] == [kept_step.id]


def test_delete_profile_maps_an_integrity_error_to_in_use(db_session, monkeypatch):
    profile = _profile(db_session, name="Referenced")
    rollbacks = _fail_next_commit(monkeypatch, db_session)

    with pytest.raises(MashProfileInUse) as exc:
        svc.delete_profile(db_session, profile.id)

    assert exc.value.detail == (
        "Mash profile is still referenced by another record and could not be "
        "deleted (ValueError)."
    )
    assert rollbacks == [True]
    assert svc.get_profile(db_session, profile.id).name == "Referenced"


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def test_create_step_belongs_to_the_profile_in_the_path(db_session):
    profile = _profile(db_session, name="Stepped")
    other = _profile(db_session, name="Other")

    # A ``mash_id`` in the body does not move the step to another profile.
    step = _step(
        db_session, profile.id, "Sacc", step_temp=66.5, step_time=60, mash_id=other.id
    )

    assert step.mash_id == profile.id
    assert (step.step_temp, step.step_time) == (66.5, 60)
    assert svc.list_steps(db_session, other.id) == []


def test_list_steps_is_in_the_order_they_were_added(db_session):
    profile = _profile(db_session, name="Ordered")
    for name in ("Protein", "Sacc", "Mash Out"):
        _step(db_session, profile.id, name)

    assert [s.name for s in svc.list_steps(db_session, profile.id)] == [
        "Protein", "Sacc", "Mash Out",
    ]


def test_update_step_writes_what_was_sent_and_never_moves_it(db_session):
    profile = _profile(db_session, name="Home")
    other = _profile(db_session, name="Away")
    step = _step(db_session, profile.id, "Sacc", step_temp=66, step_time=60)

    updated = svc.update_step(
        db_session, step.id, schemas.MashStepBase(step_temp=68, mash_id=other.id)
    )

    assert (updated.name, updated.step_temp, updated.step_time) == ("Sacc", 68, 60)
    assert updated.mash_id == profile.id


def test_delete_step_returns_the_row_it_removed(db_session):
    profile = _profile(db_session, name="Short")
    step = _step(db_session, profile.id, "Gone")
    step_id = step.id

    deleted = svc.delete_step(db_session, step_id)

    assert (deleted.id, deleted.name) == (step_id, "Gone")
    with pytest.raises(MashStepNotFound):
        svc.get_step(db_session, step_id)


# --------------------------------------------------------------------------
# A mash profile needs a name (#611)
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", [None, "", "   "], ids=["none", "empty", "blank"])
def test_create_profile_refuses_no_name_before_writing(db_session, name):
    with pytest.raises(MashProfileNameRequired) as exc:
        svc.create_profile(db_session, schemas.MashProfileBase(name=name))

    assert exc.value.detail == "A mash profile needs a name."
    assert isinstance(exc.value, MashProfileError)
    assert db_session.query(models.MashProfiles).count() == 0


@pytest.mark.parametrize("name", [None, "", "   "], ids=["none", "empty", "blank"])
def test_update_profile_refuses_clearing_the_name(db_session, name):
    profile = _profile(db_session, name="Named")

    with pytest.raises(MashProfileNameRequired):
        svc.update_profile(
            db_session, profile.id, schemas.MashProfileBase(name=name)
        )

    db_session.expire_all()
    assert svc.get_profile(db_session, profile.id).name == "Named"


@pytest.mark.parametrize(
    "schema_name, body",
    [
        ("MashProfileCreate", {}),
        ("MashProfileCreate", {"name": None}),
        ("MashProfileCreate", {"name": " "}),
        ("MashProfileUpdate", {"name": None}),
        ("MashProfileUpdate", {"name": ""}),
    ],
)
def test_the_request_schemas_refuse_no_name(schema_name, body):
    schema = getattr(schemas, schema_name)

    with pytest.raises(ValidationError) as exc:
        schema.model_validate(body)

    errors = exc.value.errors()
    assert [e["loc"] for e in errors] == [("name",)]
    assert errors[0]["msg"] == "A mash profile needs a name."


def test_the_request_schemas_trim_the_name_and_update_may_leave_it_out():
    assert schemas.MashProfileCreate(name="  Lager ").name == "Lager"
    assert schemas.MashProfileUpdate(name=" Ale ").name == "Ale"
    update = schemas.MashProfileUpdate.model_validate({"ph": 5.2})
    assert "name" not in update.model_dump(exclude_unset=True)


def test_the_read_schema_still_takes_a_nameless_row(db_session):
    db_session.add(models.MashProfiles(name=None))
    db_session.commit()
    row = db_session.query(models.MashProfiles).one()

    assert schemas.MashProfile.model_validate(row).name is None
