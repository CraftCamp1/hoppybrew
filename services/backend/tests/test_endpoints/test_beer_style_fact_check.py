"""Tests for beer-style fact-check / verification status (issue #45)."""

from Database.Models.beer_styles import BeerStyle


def _style(db, name="Test Style"):
    s = BeerStyle(name=name)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def test_new_style_defaults_to_draft(client, db_session):
    s = _style(db_session)
    resp = client.get(f"/beer-styles/{s.id}")
    assert resp.status_code == 200
    assert resp.json()["fact_check_status"] == "draft"


def test_verify_sets_status_and_timestamp(client, db_session):
    s = _style(db_session)
    resp = client.patch(
        f"/beer-styles/{s.id}/fact-check",
        json={"status": "verified", "verified_by": "alice", "notes": "checked"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["fact_check_status"] == "verified"
    assert body["verified_by"] == "alice"
    assert body["verified_at"] is not None
    assert body["fact_check_notes"] == "checked"


def test_back_to_draft_clears_verification(client, db_session):
    s = _style(db_session)
    client.patch(
        f"/beer-styles/{s.id}/fact-check",
        json={"status": "verified", "verified_by": "a"},
    )
    resp = client.patch(
        f"/beer-styles/{s.id}/fact-check", json={"status": "draft"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["fact_check_status"] == "draft"
    assert body["verified_at"] is None
    assert body["verified_by"] is None


def test_invalid_status_is_422(client, db_session):
    s = _style(db_session)
    resp = client.patch(
        f"/beer-styles/{s.id}/fact-check", json={"status": "bogus"}
    )
    assert resp.status_code == 422


def test_missing_style_is_404(client):
    resp = client.patch(
        "/beer-styles/999999/fact-check", json={"status": "verified"}
    )
    assert resp.status_code == 404
