import Database.Models as models


def test_create_fermentation_profile_without_steps(client, db_session):
    """Test creating a basic fermentation profile without steps"""
    profile_data = {
        "name": "Test Ale Profile",
        "description": "A test fermentation profile",
        "is_pressurized": False,
        "is_template": True,
    }

    response = client.post("/fermentation-profiles", json=profile_data)
    assert response.status_code == 201

    payload = response.json()
    assert payload["name"] == "Test Ale Profile"
    assert payload["description"] == "A test fermentation profile"
    assert payload["is_pressurized"] is False
    assert payload["is_template"] is True
    assert "id" in payload
    assert "created_at" in payload
    assert "updated_at" in payload
    assert payload["steps"] == []


def test_create_fermentation_profile_with_steps(client, db_session):
    """Test creating a fermentation profile with steps"""
    profile_data = {
        "name": "Complete Ale Profile",
        "description": "Ale profile with fermentation steps",
        "is_pressurized": False,
        "is_template": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary Fermentation",
                "step_type": "primary",
                "temperature": 20,
                "duration_days": 7,
                "ramp_days": 0,
                "notes": "Primary fermentation phase",
            },
            {
                "step_order": 2,
                "name": "Conditioning",
                "step_type": "conditioning",
                "temperature": 18,
                "duration_days": 7,
                "ramp_days": 1,
            },
        ],
    }

    response = client.post("/fermentation-profiles", json=profile_data)
    assert response.status_code == 201

    payload = response.json()
    assert payload["name"] == "Complete Ale Profile"
    assert len(payload["steps"]) == 2
    assert payload["steps"][0]["name"] == "Primary Fermentation"
    assert payload["steps"][0]["temperature"] == "20.00"
    assert payload["steps"][0]["duration_days"] == 7
    assert payload["steps"][1]["name"] == "Conditioning"
    assert payload["steps"][1]["ramp_days"] == 1


def test_get_all_fermentation_profiles(client, db_session):
    """Test getting all fermentation profiles"""
    # Create test profiles
    profile1 = models.FermentationProfiles(
        name="Ale Profile",
        description="Standard ale",
        is_pressurized=False,
        is_template=True,
    )
    profile2 = models.FermentationProfiles(
        name="Lager Profile",
        description="Standard lager",
        is_pressurized=False,
        is_template=True,
    )
    db_session.add(profile1)
    db_session.add(profile2)
    db_session.commit()

    response = client.get("/fermentation-profiles")
    assert response.status_code == 200

    payload = response.json()
    assert isinstance(payload, list)
    assert len(payload) == 2
    assert any(p["name"] == "Ale Profile" for p in payload)
    assert any(p["name"] == "Lager Profile" for p in payload)


def test_get_fermentation_profile_by_id(client, db_session):
    """Test getting a specific fermentation profile by ID"""
    profile = models.FermentationProfiles(
        name="Test Profile",
        description="Test description",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    # Add a step
    step = models.FermentationSteps(
        fermentation_profile_id=profile.id,
        step_order=1,
        name="Primary",
        step_type="primary",
        temperature=20,
        duration_days=7,
    )
    db_session.add(step)
    db_session.commit()

    response = client.get(f"/fermentation-profiles/{profile.id}")
    assert response.status_code == 200

    payload = response.json()
    assert payload["name"] == "Test Profile"
    assert len(payload["steps"]) == 1
    assert payload["steps"][0]["name"] == "Primary"


def test_get_fermentation_profile_not_found(client, db_session):
    """Test getting a non-existent fermentation profile"""
    response = client.get("/fermentation-profiles/99999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_update_fermentation_profile(client, db_session):
    """Test updating a fermentation profile"""
    profile = models.FermentationProfiles(
        name="Original Name",
        description="Original description",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    update_data = {
        "name": "Updated Name",
        "description": "Updated description",
        "is_pressurized": True,
    }

    response = client.put(f"/fermentation-profiles/{profile.id}", json=update_data)
    assert response.status_code == 200

    payload = response.json()
    assert payload["name"] == "Updated Name"
    assert payload["description"] == "Updated description"
    assert payload["is_pressurized"] is True


def test_delete_fermentation_profile(client, db_session):
    """Test deleting a fermentation profile"""
    profile = models.FermentationProfiles(
        name="To Delete",
        description="Will be deleted",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    profile_id = profile.id

    response = client.delete(f"/fermentation-profiles/{profile_id}")
    assert response.status_code == 204

    # Verify it's deleted
    deleted_profile = (
        db_session.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.id == profile_id)
        .first()
    )
    assert deleted_profile is None


def test_delete_fermentation_profile_cascades_to_steps(client, db_session):
    """Test that deleting a profile also deletes its steps"""
    profile = models.FermentationProfiles(
        name="Profile with Steps",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    profile_id = profile.id

    # Add steps
    step1 = models.FermentationSteps(
        fermentation_profile_id=profile_id,
        step_order=1,
        name="Step 1",
        step_type="primary",
    )
    step2 = models.FermentationSteps(
        fermentation_profile_id=profile_id,
        step_order=2,
        name="Step 2",
        step_type="conditioning",
    )
    db_session.add(step1)
    db_session.add(step2)
    db_session.commit()

    # Delete the profile
    response = client.delete(f"/fermentation-profiles/{profile_id}")
    assert response.status_code == 204

    # Verify steps are also deleted
    remaining_steps = (
        db_session.query(models.FermentationSteps)
        .filter(models.FermentationSteps.fermentation_profile_id == profile_id)
        .all()
    )
    assert len(remaining_steps) == 0


def test_get_fermentation_steps(client, db_session):
    """Test getting steps for a profile"""
    profile = models.FermentationProfiles(
        name="Test Profile",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    # Add steps
    step1 = models.FermentationSteps(
        fermentation_profile_id=profile.id,
        step_order=1,
        name="Primary",
        step_type="primary",
        temperature=20,
        duration_days=7,
    )
    step2 = models.FermentationSteps(
        fermentation_profile_id=profile.id,
        step_order=2,
        name="Secondary",
        step_type="secondary",
        temperature=18,
        duration_days=14,
    )
    db_session.add(step1)
    db_session.add(step2)
    db_session.commit()

    response = client.get(f"/fermentation-profiles/{profile.id}/steps")
    assert response.status_code == 200

    payload = response.json()
    assert len(payload) == 2
    assert payload[0]["name"] == "Primary"
    assert payload[1]["name"] == "Secondary"


def test_add_fermentation_step(client, db_session):
    """Test adding a step to a profile"""
    profile = models.FermentationProfiles(
        name="Test Profile",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    step_data = {
        "step_order": 1,
        "name": "New Step",
        "step_type": "primary",
        "temperature": 20,
        "duration_days": 7,
        "ramp_days": 0,
        "notes": "Test step",
    }

    response = client.post(f"/fermentation-profiles/{profile.id}/steps", json=step_data)
    assert response.status_code == 201

    payload = response.json()
    assert payload["name"] == "New Step"
    assert payload["fermentation_profile_id"] == profile.id
    assert payload["temperature"] == "20.00"


def test_update_fermentation_step(client, db_session):
    """Test updating a fermentation step"""
    profile = models.FermentationProfiles(
        name="Test Profile",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    step = models.FermentationSteps(
        fermentation_profile_id=profile.id,
        step_order=1,
        name="Original Step",
        step_type="primary",
        temperature=20,
        duration_days=7,
    )
    db_session.add(step)
    db_session.commit()
    db_session.refresh(step)

    update_data = {
        "name": "Updated Step",
        "temperature": 22,
        "duration_days": 10,
    }

    response = client.put(f"/fermentation-steps/{step.id}", json=update_data)
    assert response.status_code == 200

    payload = response.json()
    assert payload["name"] == "Updated Step"
    assert payload["temperature"] == "22.00"
    assert payload["duration_days"] == 10


def test_delete_fermentation_step(client, db_session):
    """Test deleting a fermentation step"""
    profile = models.FermentationProfiles(
        name="Test Profile",
        is_pressurized=False,
        is_template=False,
    )
    db_session.add(profile)
    db_session.commit()
    profile_id = profile.id

    step = models.FermentationSteps(
        fermentation_profile_id=profile_id,
        step_order=1,
        name="To Delete",
        step_type="primary",
    )
    db_session.add(step)
    db_session.commit()
    step_id = step.id

    response = client.delete(f"/fermentation-steps/{step_id}")
    assert response.status_code == 204

    # Verify it's deleted
    deleted_step = (
        db_session.query(models.FermentationSteps)
        .filter(models.FermentationSteps.id == step_id)
        .first()
    )
    assert deleted_step is None


def test_pressurized_fermentation_with_pressure(client, db_session):
    """Test creating a pressurized fermentation profile with pressure values"""
    profile_data = {
        "name": "Pressurized Lager",
        "description": "Lager with pressurized fermentation",
        "is_pressurized": True,
        "is_template": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary Fermentation",
                "step_type": "primary",
                "temperature": 10,
                "duration_days": 14,
                "ramp_days": 0,
                "pressure_psi": 15,
            },
        ],
    }

    response = client.post("/fermentation-profiles", json=profile_data)
    assert response.status_code == 201

    payload = response.json()
    assert payload["is_pressurized"] is True
    assert payload["steps"][0]["pressure_psi"] == "15.00"


# ---------------------------------------------------------------------------
# uq_fermentation_profiles_name (#224, migration 0047)
# ---------------------------------------------------------------------------
#
# These are endpoint tests on purpose. The model-level guards in
# tests/test_migrations/test_t4_model_contracts.py prove the constraint
# exists; they cannot see that the API answered 500, which is what it did
# until the create/update paths were paired with the constraint.


def test_creating_a_duplicate_profile_name_is_a_409(client, db_session):
    """Not a 500. The user can fix a name clash; say which name clashed."""
    first = client.post(
        "/fermentation-profiles",
        json={"name": "Clean Ale", "description": "mine"},
    )
    assert first.status_code == 201

    second = client.post(
        "/fermentation-profiles",
        json={"name": "Clean Ale", "description": "also mine"},
    )
    assert second.status_code == 409, second.text
    assert second.json()["detail"] == (
        "Fermentation profile with name 'Clean Ale' already exists"
    )

    # The first profile is untouched and still the only one with that name.
    assert (
        db_session.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.name == "Clean Ale")
        .count()
        == 1
    )


def test_a_duplicate_name_with_steps_is_a_409_and_writes_nothing(
    client, db_session
):
    """The create path flushes before adding steps; neither half survives."""
    assert (
        client.post("/fermentation-profiles", json={"name": "Lager"}).status_code
        == 201
    )
    steps_before = db_session.query(models.FermentationSteps).count()

    response = client.post(
        "/fermentation-profiles",
        json={
            "name": "Lager",
            "steps": [
                {
                    "step_order": 1,
                    "name": "Primary",
                    "step_type": "primary",
                    "temperature": 10,
                    "duration_days": 14,
                }
            ],
        },
    )
    assert response.status_code == 409, response.text
    assert db_session.query(models.FermentationSteps).count() == steps_before


def test_renaming_onto_an_existing_profile_name_is_a_409(client, db_session):
    """PUT is the other half of the same rule."""
    taken = client.post("/fermentation-profiles", json={"name": "Saison"})
    assert taken.status_code == 201
    mine = client.post("/fermentation-profiles", json={"name": "Hefeweizen"})
    assert mine.status_code == 201
    mine_id = mine.json()["id"]

    response = client.put(
        f"/fermentation-profiles/{mine_id}", json={"name": "Saison"}
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Fermentation profile with name 'Saison' already exists"
    )

    # The rename was refused, not half-applied.
    db_session.expire_all()
    unchanged = (
        db_session.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.id == mine_id)
        .one()
    )
    assert unchanged.name == "Hefeweizen"


def test_renaming_a_profile_to_its_own_name_still_works(client, db_session):
    """The self-match must not be read as a conflict."""
    created = client.post(
        "/fermentation-profiles", json={"name": "Kveik", "description": "before"}
    )
    profile_id = created.json()["id"]

    response = client.put(
        f"/fermentation-profiles/{profile_id}",
        json={"name": "Kveik", "description": "after"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["description"] == "after"


def test_updating_other_fields_does_not_trip_the_name_check(client, db_session):
    """A PUT that omits the name must not collide with itself."""
    created = client.post("/fermentation-profiles", json={"name": "Brett"})
    profile_id = created.json()["id"]

    response = client.put(
        f"/fermentation-profiles/{profile_id}", json={"is_pressurized": True}
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_pressurized"] is True
    assert response.json()["name"] == "Brett"


def test_the_session_is_usable_after_a_rejected_duplicate(client, db_session):
    """A 409 must leave the session clean, not poisoned for the next write."""
    assert (
        client.post("/fermentation-profiles", json={"name": "Dupe"}).status_code
        == 201
    )
    assert (
        client.post("/fermentation-profiles", json={"name": "Dupe"}).status_code
        == 409
    )

    after = client.post("/fermentation-profiles", json={"name": "Fine"})
    assert after.status_code == 201, after.text


def test_the_create_net_answers_409_if_the_pre_check_is_bypassed(
    client, db_session, monkeypatch
):
    """The safety net behind the create pre-check.

    The pre-check and the unique index test the same thing, so the only way
    to reach the net in real life is the race between them. Disabling the
    pre-check reaches it deterministically.

    This file runs on **SQLite only** - ``tests/conftest.py`` pins the test
    engine to SQLite in-memory, and the CI job that has a PostgreSQL service
    runs ``tests/test_migrations/`` rather than this directory. The
    PostgreSQL half of the marker matching
    (``uq_fermentation_profiles_name`` rather than
    ``fermentation_profiles.name``) is covered by
    ``tests/test_migrations/test_t4_schema_postgres.py``.
    """
    from api.endpoints import fermentation_profiles as endpoint

    assert (
        client.post("/fermentation-profiles", json={"name": "Raced"}).status_code
        == 201
    )

    monkeypatch.setattr(
        endpoint, "_assert_name_available", lambda *args, **kwargs: None
    )

    response = client.post("/fermentation-profiles", json={"name": "Raced"})
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Fermentation profile with name 'Raced' already exists"
    )


def test_the_update_net_answers_409_if_the_pre_check_is_bypassed(
    client, db_session, monkeypatch
):
    """The same net on the rename path, which is where it first went wrong.

    The first version of this code passed ``update_data.get("name",
    db_profile.name)`` into the handler. Python evaluates that default
    eagerly, so the ORM attribute was read while the session still held a
    failed flush - ``PendingRollbackError``, and a 500 from the one branch
    whose whole job is to answer 409. Only the create path had a net test,
    which is why CI stayed green on it.
    """
    from api.endpoints import fermentation_profiles as endpoint

    assert (
        client.post("/fermentation-profiles", json={"name": "Taken"}).status_code
        == 201
    )
    mine = client.post("/fermentation-profiles", json={"name": "Mine"})
    assert mine.status_code == 201
    mine_id = mine.json()["id"]

    monkeypatch.setattr(
        endpoint, "_assert_name_available", lambda *args, **kwargs: None
    )

    response = client.put(
        f"/fermentation-profiles/{mine_id}", json={"name": "Taken"}
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Fermentation profile with name 'Taken' already exists"
    )

    # The rename was refused and the session recovered, so the next write works.
    db_session.expire_all()
    assert (
        db_session.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.id == mine_id)
        .one()
        .name
        == "Mine"
    )
    assert (
        client.post("/fermentation-profiles", json={"name": "After"}).status_code
        == 201
    )
