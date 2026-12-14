"""ORM relationship parity between MashProfiles and MashStep (issue #226)."""

from Database.Models import MashProfiles, MashStep


def test_mash_profile_steps_returns_ordered_steps(db_session):
    profile = MashProfiles(name="Single Infusion", notes="")
    db_session.add(profile)
    db_session.flush()

    # Add steps out of id order to prove the relationship orders by MashStep.id.
    db_session.add(MashStep(mash_id=profile.id, name="Mash Out", type="Temperature"))
    db_session.add(MashStep(mash_id=profile.id, name="Saccharification", type="Infusion"))
    db_session.commit()

    db_session.refresh(profile)
    step_ids = [s.id for s in profile.steps]
    assert step_ids == sorted(step_ids)
    assert [s.name for s in profile.steps] == ["Mash Out", "Saccharification"]

    # Inverse back_populates works too.
    assert profile.steps[0].profile is profile


def test_deleting_mash_profile_cascades_to_steps(db_session):
    profile = MashProfiles(name="Cascade", notes="")
    db_session.add(profile)
    db_session.flush()
    db_session.add(MashStep(mash_id=profile.id, name="Step", type="Infusion"))
    db_session.commit()

    db_session.delete(profile)
    db_session.commit()

    assert db_session.query(MashStep).count() == 0
