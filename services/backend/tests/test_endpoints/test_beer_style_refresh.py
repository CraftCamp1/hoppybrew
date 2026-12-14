"""Tests for beer-style refresh control plane (issue #46)."""

from pathlib import Path

from Database.Models.beer_style_refresh_run import BeerStyleRefreshRun
from Database.timestamps import utc_now

_FIXTURE_PAGE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "ba_styles_2026.html"
).read_text(encoding="utf-8")


def _run(db, status, imported=None, total=None):
    r = BeerStyleRefreshRun(
        status=status,
        created_at=utc_now(),
        imported_count=imported,
        total_count=total,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def test_status_is_null_when_no_runs(client):
    resp = client.get("/refresh-beer-styles/status")
    assert resp.status_code == 200
    assert resp.json() is None


def test_status_returns_latest_run(client, db_session):
    _run(db_session, "success", imported=2, total=120)
    latest = _run(db_session, "running")
    resp = client.get("/refresh-beer-styles/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == latest.id
    assert body["status"] == "running"


def test_runs_list_is_newest_first(client, db_session):
    older = _run(db_session, "success")
    newer = _run(db_session, "failed")
    resp = client.get("/refresh-beer-styles/runs?limit=5")
    assert resp.status_code == 200
    ids = [r["id"] for r in resp.json()]
    assert ids[0] == newer.id
    assert older.id in ids


def test_trigger_creates_and_completes_a_run(client, monkeypatch):
    calls = {"n": 0}

    def fake_scrape(html=None):
        calls["n"] += 1

    # Since #438 the run also fetches and parses the guideline pages into
    # beer_styles, so both the page fetch and the legacy style_guidelines
    # scrape are stubbed here. What this test is about is the run row.
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing."
        "scrape_and_process_beer_styles",
        fake_scrape,
    )
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing.fetch_page",
        lambda url: _FIXTURE_PAGE,
    )

    resp = client.post("/refresh-beer-styles")
    assert resp.status_code == 200
    task_id = int(resp.json()["task_id"])

    # TestClient runs the background task; the (faked) scrape ran and the run
    # was marked success.
    assert calls["n"] == 1
    status = client.get("/refresh-beer-styles/status").json()
    assert status["id"] == task_id
    assert status["status"] == "success"
    assert status["finished_at"] is not None
