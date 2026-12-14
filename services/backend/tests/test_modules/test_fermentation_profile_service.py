"""The fermentation profile service, called directly: no ``TestClient`` (#313).

``test_fermentation_profiles.py`` and ``test_profile_owner.py`` prove the
routes still answer the same; these pin the service functions themselves: the
refusals, the unique-name rule and its net behind the pre-check, the steps,
and that a refusal is raised before anything is written.
"""

import pytest
from sqlalchemy.exc import IntegrityError

import Database.Models as models
import Database.Schemas.fermentation_profiles as schemas
from modules import fermentation_profile_service as svc
from modules.fermentation_profile_service import (
    FermentationProfileConflict,
    FermentationProfileError,
    FermentationProfileNameTaken,
    FermentationProfileNotFound,
    FermentationStepNotFound,
)


def _step(order, name="Step", **fields):
    data = {"step_order": order, "name": name, "step_type": "primary", "ramp_days": 0}
    data.update(fields)
    return schemas.FermentationStepCreate(**data)


def _profile(db, name="Ale", steps=None, **fields):
    return svc.create_profile(
        db, schemas.FermentationProfileCreate(name=name, steps=steps, **fields)
    )


def _user(db, username="ferm-owner"):
    user = models.Users(
        username=username, email=f"{username}@example.com", hashed_password="x"
    )
    db.add(user)
    db.commit()
    return user


def _skip_check(*args, **kwargs):
    return None


def test_not_found_errors_carry_the_old_detail(db_session):
    for call in (
        lambda: svc.get_profile(db_session, 999),
        lambda: svc.update_profile(
            db_session, 999, schemas.FermentationProfileUpdate(name="x")),
        lambda: svc.delete_profile(db_session, 999),
        lambda: svc.list_steps(db_session, 999),
        lambda: svc.add_step(db_session, 999, _step(1)),
    ):
        with pytest.raises(FermentationProfileNotFound) as exc:
            call()
        assert exc.value.detail == "Fermentation profile not found"
        assert isinstance(exc.value, FermentationProfileError)

    for call in (
        lambda: svc.get_step(db_session, 999),
        lambda: svc.update_step(
            db_session, 999, schemas.FermentationStepUpdate(notes="x")),
        lambda: svc.delete_step(db_session, 999),
    ):
        with pytest.raises(FermentationStepNotFound) as exc:
            call()
        assert exc.value.detail == "Fermentation step not found"

    assert db_session.query(models.FermentationSteps).count() == 0


def test_create_writes_the_profile_its_steps_and_its_owner(db_session):
    owner = _user(db_session)

    profile = svc.create_profile(db_session, schemas.FermentationProfileCreate(
        name="Lager", is_pressurized=True,
        steps=[_step(2, "Rest", temperature=2), _step(1, "Primary", temperature=10)],
    ), owner_id=owner.id)

    assert profile.owner_id == owner.id
    assert profile.is_pressurized is True
    assert {s.name for s in profile.steps} == {"Rest", "Primary"}
    assert [s.name for s in svc.list_steps(db_session, profile.id)] == ["Primary", "Rest"]


def test_a_taken_name_is_refused_before_anything_is_written(db_session):
    _profile(db_session)

    with pytest.raises(FermentationProfileNameTaken) as exc:
        _profile(db_session, steps=[_step(1)])
    assert exc.value.detail == "Fermentation profile with name 'Ale' already exists"
    assert db_session.query(models.FermentationProfiles).count() == 1
    assert db_session.query(models.FermentationSteps).count() == 0


def test_the_database_net_behind_the_pre_check_on_create(db_session):
    _profile(db_session)

    with pytest.raises(FermentationProfileConflict) as exc:
        svc.create_profile(
            db_session,
            schemas.FermentationProfileCreate(name="Ale", steps=[_step(1)]),
            name_check=_skip_check,
        )
    assert exc.value.detail == "Fermentation profile with name 'Ale' already exists"
    assert isinstance(exc.value.__cause__, IntegrityError)

    # Rolled back: nothing half-written, and the session works again.
    assert db_session.query(models.FermentationProfiles).count() == 1
    assert db_session.query(models.FermentationSteps).count() == 0
    assert _profile(db_session, "After").name == "After"


def test_rename_pre_check_and_net(db_session):
    _profile(db_session, "Taken")
    mine = _profile(db_session, "Mine")

    with pytest.raises(FermentationProfileNameTaken):
        svc.update_profile(
            db_session, mine.id, schemas.FermentationProfileUpdate(name="Taken"))

    with pytest.raises(FermentationProfileConflict) as exc:
        svc.update_profile(
            db_session, mine.id, schemas.FermentationProfileUpdate(name="Taken"),
            name_check=_skip_check,
        )
    assert exc.value.detail == "Fermentation profile with name 'Taken' already exists"

    db_session.expire_all()
    assert svc.get_profile(db_session, mine.id).name == "Mine"


def test_renaming_to_its_own_name_skips_the_check(db_session):
    mine = _profile(db_session, "Mine")
    checked = []

    svc.update_profile(
        db_session, mine.id,
        schemas.FermentationProfileUpdate(name="Mine", description="d"),
        name_check=lambda *a, **k: checked.append(a),
    )
    assert checked == []

    svc.update_profile(
        db_session, mine.id, schemas.FermentationProfileUpdate(name="New"),
        name_check=lambda db, name, **k: checked.append((name, k)),
    )
    assert checked == [("New", {"exclude_id": mine.id})]


def test_another_integrity_error_gets_the_general_conflict_sentence(
    db_session, monkeypatch
):
    profile = _profile(db_session)
    rollbacks = []
    real_rollback = db_session.rollback

    def commit():
        raise IntegrityError("stmt", {}, ValueError("fk_something"))

    def rollback():
        rollbacks.append(True)
        real_rollback()

    monkeypatch.setattr(db_session, "commit", commit)
    monkeypatch.setattr(db_session, "rollback", rollback)

    with pytest.raises(FermentationProfileConflict) as exc:
        svc.update_profile(
            db_session, profile.id,
            schemas.FermentationProfileUpdate(description="x"))
    assert exc.value.detail == "Fermentation profile conflicts with existing data"
    assert rollbacks == [True]


def test_any_other_write_failure_is_rolled_back_and_re_raised(db_session, monkeypatch):
    rollbacks = []
    real_rollback = db_session.rollback

    def commit():
        raise RuntimeError("disk full")

    def rollback():
        rollbacks.append(True)
        real_rollback()

    monkeypatch.setattr(db_session, "commit", commit)
    monkeypatch.setattr(db_session, "rollback", rollback)

    with pytest.raises(RuntimeError, match="disk full"):
        _profile(db_session)
    assert rollbacks == [True]


def test_update_is_partial(db_session):
    profile = _profile(db_session, description="keep")

    profile = svc.update_profile(
        db_session, profile.id, schemas.FermentationProfileUpdate(is_template=True))

    assert (profile.is_template, profile.description, profile.name) == (True, "keep", "Ale")


def test_list_query_and_count(db_session):
    _profile(db_session, "A", steps=[_step(1), _step(2)])
    _profile(db_session, "B")

    assert svc.profile_count(db_session) == 2
    profiles = svc.profile_list_query(db_session).all()
    assert sorted(p.name for p in profiles) == ["A", "B"]


def test_delete_takes_the_profile_and_its_steps(db_session):
    profile = _profile(db_session, steps=[_step(1), _step(2)])
    other = _profile(db_session, "Other", steps=[_step(1)])

    svc.delete_profile(db_session, profile.id)

    assert [p.id for p in db_session.query(models.FermentationProfiles)] == [other.id]
    assert [s.fermentation_profile_id for s in db_session.query(models.FermentationSteps)] == [
        other.id]


def test_steps_add_update_delete(db_session):
    profile = _profile(db_session)

    step = svc.add_step(db_session, profile.id, _step(1, "Primary", temperature=19))
    assert step.fermentation_profile_id == profile.id
    assert svc.get_step(db_session, step.id) is step

    step = svc.update_step(
        db_session, step.id, schemas.FermentationStepUpdate(temperature=18.5))
    assert (float(step.temperature), step.name) == (18.5, "Primary")

    svc.delete_step(db_session, step.id)
    assert svc.list_steps(db_session, profile.id) == []
