"""Pagination adoption sweep — one ``limit`` test per newly paginated router (issue #235).

Every list GET wrapped in this sweep routes through ``modules.pagination.paginate``,
so it must (a) accept ``skip``/``limit`` query params, (b) slice the result when
``limit`` is given, and (c) always emit the ``X-Total-Count`` header. Each test
below seeds at least two rows, then asserts ``?limit=1`` returns a single record
while the header still reports the full count.
"""

import Database.Models as models


def _assert_limit_works(resp, *, min_total=2):
    """Shared assertion: limited page has one row, header shows full count."""
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert isinstance(body, list)
    assert len(body) == 1
    assert "X-Total-Count" in resp.headers
    assert int(resp.headers["X-Total-Count"]) >= min_total


# ---------------------------------------------------------------------------
# devices
# ---------------------------------------------------------------------------
def test_devices_limit(client):
    for i in range(2):
        r = client.post(
            "/devices", json={"name": f"Dev {i}", "device_type": "ispindel"}
        )
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/devices", params={"limit": 1}))


# ---------------------------------------------------------------------------
# equipment_profiles
# ---------------------------------------------------------------------------
def test_equipment_profiles_limit(client):
    for i in range(2):
        r = client.post("/equipment-profiles", json={"name": f"Equip {i}"})
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/equipment-profiles", params={"limit": 1}))


# ---------------------------------------------------------------------------
# water_profiles
# ---------------------------------------------------------------------------
def test_water_profiles_limit(client):
    for i in range(2):
        r = client.post("/water-profiles", json={"name": f"Water {i}"})
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/water-profiles", params={"limit": 1}))


# ---------------------------------------------------------------------------
# styles
# ---------------------------------------------------------------------------
def test_styles_limit(client, db_session):
    db_session.add_all(
        [
            models.Styles(name="Style A", category="Cat", type="Ale"),
            models.Styles(name="Style B", category="Cat", type="Ale"),
        ]
    )
    db_session.commit()
    _assert_limit_works(client.get("/styles", params={"limit": 1}))


# ---------------------------------------------------------------------------
# style_guidelines
# ---------------------------------------------------------------------------
def test_style_guidelines_limit(client):
    for i in range(2):
        r = client.post(
            "/style-guidelines",
            json={
                "block_heading": f"Guideline {i}",
                "circle_image": "http://example.com/i.png",
                "category": "Ale",
            },
        )
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/style-guidelines", params={"limit": 1}))


# ---------------------------------------------------------------------------
# beer_styles: style guideline sources
# ---------------------------------------------------------------------------
def test_style_guideline_sources_limit(client, db_session):
    db_session.add_all(
        [
            models.StyleGuidelineSource(name="BJCP 2021", year=2021),
            models.StyleGuidelineSource(name="BA 2025", year=2025),
        ]
    )
    db_session.commit()
    _assert_limit_works(
        client.get("/style-guideline-sources", params={"limit": 1})
    )


# ---------------------------------------------------------------------------
# beer_styles: style categories
# ---------------------------------------------------------------------------
def test_style_categories_limit(client, db_session):
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)
    db_session.add_all(
        [
            models.StyleCategory(
                guideline_source_id=source.id, name="American Ale", code="18"
            ),
            models.StyleCategory(
                guideline_source_id=source.id, name="American IPA", code="21"
            ),
        ]
    )
    db_session.commit()
    _assert_limit_works(client.get("/style-categories", params={"limit": 1}))


# ---------------------------------------------------------------------------
# mash_profiles
# ---------------------------------------------------------------------------
def test_mash_profiles_limit(client):
    for i in range(2):
        r = client.post("/mash", json={"name": f"Mash {i}"})
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/mash", params={"limit": 1}))


# ---------------------------------------------------------------------------
# stock_ledger: shopping list (wanted items)
# ---------------------------------------------------------------------------
def test_wanted_items_limit(client):
    for i in range(2):
        r = client.post("/inventory/wanted", json={"custom_name": f"Want {i}"})
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/inventory/wanted", params={"limit": 1}))


# ---------------------------------------------------------------------------
# ingredient_library: suppliers
# ---------------------------------------------------------------------------
def test_library_suppliers_limit(client):
    for i in range(2):
        r = client.post("/library/suppliers", json={"name": f"Supplier {i}"})
        assert r.status_code < 300, r.text
    _assert_limit_works(
        client.get("/library/suppliers", params={"limit": 1})
    )


# ---------------------------------------------------------------------------
# references
# ---------------------------------------------------------------------------
def test_references_limit(client, db_session):
    db_session.add_all(
        [
            models.References(name="Ref A", url="http://a.example.com"),
            models.References(name="Ref B", url="http://b.example.com"),
        ]
    )
    db_session.commit()
    _assert_limit_works(client.get("/references", params={"limit": 1}))


# ---------------------------------------------------------------------------
# fermentation_profiles
# ---------------------------------------------------------------------------
def test_fermentation_profiles_limit(client, db_session):
    db_session.add_all(
        [
            models.FermentationProfiles(name="Ferm A"),
            models.FermentationProfiles(name="Ferm B"),
        ]
    )
    db_session.commit()
    _assert_limit_works(
        client.get("/fermentation-profiles", params={"limit": 1})
    )


# ---------------------------------------------------------------------------
# questions
# ---------------------------------------------------------------------------
def test_questions_limit(client):
    for i in range(2):
        r = client.post(
            "/questions",
            json={
                "question_text": f"Question {i}?",
                "choices": [{"choice_text": "Yes", "is_correct": True}],
            },
        )
        assert r.status_code < 300, r.text
    _assert_limit_works(client.get("/questions", params={"limit": 1}))


# ---------------------------------------------------------------------------
# users (admin only — authenticate with a real bearer token)
# ---------------------------------------------------------------------------
def test_users_limit(client, db_session):
    from auth import get_password_hash
    from Database.Models.users import Users, UserRole

    db_session.add_all(
        [
            Users(
                username="pg235_admin",
                email="pg235_admin@example.com",
                hashed_password=get_password_hash("pw-123456"),
                role=UserRole.admin,
                is_active=True,
            ),
            Users(
                username="pg235_viewer",
                email="pg235_viewer@example.com",
                hashed_password=get_password_hash("pw-123456"),
                role=UserRole.viewer,
                is_active=True,
            ),
        ]
    )
    db_session.commit()

    token = client.post(
        "/auth/token",
        data={"username": "pg235_admin", "password": "pw-123456"},
    ).json()["access_token"]
    resp = client.get(
        "/users",
        params={"limit": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    _assert_limit_works(resp)
