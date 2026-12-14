"""POST /refresh-beer-styles now changes the table the page reads (#438).

Until this, the Refresh button ran a scrape that wrote the legacy
``style_guidelines`` table - which nothing in the app reads - and reported
counts from it. Live's two runs say "success, 0 imported" and the styles never
changed.

The page fetch is stubbed throughout: a test must not reach out to
brewersassociation.org.
"""

from pathlib import Path

import pytest

import Database.Models as models

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MODULE = "api.endpoints.trigger_beer_styles_processing"


@pytest.fixture
def pages(monkeypatch):
    """Serve the saved pages instead of fetching, and count the fetches."""
    ba_html = (FIXTURES / "ba_styles_2026.html").read_text(encoding="utf-8")
    wbc_html = (FIXTURES / "wbc_styles_2026.html").read_text(encoding="utf-8")
    fetched = []

    def fake_fetch(url: str) -> str:
        fetched.append(url)
        return wbc_html if "worldbeercup" in url else ba_html

    monkeypatch.setattr(f"{MODULE}.fetch_page", fake_fetch)
    return fetched


@pytest.fixture
def legacy(monkeypatch):
    """Stub the legacy style_guidelines scrape; record how it was called."""
    calls = []

    def fake_scrape(html=None):
        calls.append(html)

    monkeypatch.setattr(f"{MODULE}.scrape_and_process_beer_styles", fake_scrape)
    return calls


def _source(db, name, **kwargs):
    source = models.StyleGuidelineSource(name=name, is_active=True, **kwargs)
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def test_the_button_writes_beer_styles_and_reports_what_it_did(
    client, db_session, pages, legacy
):
    source = _source(db_session, "Brewers Association 2025", year=2025)
    style = models.BeerStyle(
        guideline_source_id=source.id,
        name="New Zealand-Style India Pale Ale",
        is_custom=False,
    )
    db_session.add(style)
    db_session.commit()
    style_id = style.id

    response = client.post("/refresh-beer-styles")
    assert response.status_code == 200

    status = client.get("/refresh-beer-styles/status").json()
    assert status["status"] == "success"
    assert status["imported_count"] == 3
    assert status["updated_count"] == 1
    assert status["unchanged_count"] == 0
    assert status["total_count"] == 4
    assert status["finished_at"] is not None

    db_session.expire_all()
    refreshed = db_session.get(models.BeerStyle, style_id)
    assert refreshed.description
    assert refreshed.source_url.endswith("#936")


def test_the_button_renames_the_source_to_the_edition_it_read(
    client, db_session, pages, legacy
):
    source = _source(db_session, "Brewers Association 2025", year=2025)
    source_id = source.id

    client.post("/refresh-beer-styles")

    db_session.expire_all()
    renamed = db_session.get(models.StyleGuidelineSource, source_id)
    assert renamed.name == "Brewers Association 2026"
    assert renamed.year == 2026


def test_a_second_press_reports_everything_as_already_up_to_date(
    client, db_session, pages, legacy
):
    _source(db_session, "Brewers Association 2025")

    client.post("/refresh-beer-styles")
    client.post("/refresh-beer-styles")

    status = client.get("/refresh-beer-styles/status").json()
    assert status["imported_count"] == 0
    assert status["updated_count"] == 0
    assert status["unchanged_count"] == 4


def test_both_pages_are_fetched_once_each(client, db_session, pages, legacy):
    _source(db_session, "Brewers Association 2025")

    client.post("/refresh-beer-styles")

    assert len(pages) == 2
    assert sum("worldbeercup" in url for url in pages) == 1
    assert sum("brewersassociation" in url for url in pages) == 1


def test_the_legacy_table_is_refreshed_from_the_same_page(
    client, db_session, pages, legacy
):
    """One fetch, two writers: the site is not asked for the page twice."""
    _source(db_session, "Brewers Association 2025")

    client.post("/refresh-beer-styles")

    assert len(legacy) == 1
    assert legacy[0] is not None
    assert "beer-styles" in legacy[0]


def test_a_failing_legacy_scrape_does_not_fail_the_run(
    client, db_session, pages, monkeypatch
):
    def boom(html=None):
        raise RuntimeError("style_guidelines is unhappy")

    monkeypatch.setattr(f"{MODULE}.scrape_and_process_beer_styles", boom)
    _source(db_session, "Brewers Association 2025")

    client.post("/refresh-beer-styles")

    status = client.get("/refresh-beer-styles/status").json()
    assert status["status"] == "success"
    assert "style_guidelines is unhappy" in status["error_message"]


def test_a_page_that_comes_back_wrong_fails_the_run_and_writes_nothing(
    client, db_session, monkeypatch, legacy
):
    monkeypatch.setattr(f"{MODULE}.fetch_page", lambda url: "<html>Just a moment</html>")
    source = _source(db_session, "Brewers Association 2025")
    style = models.BeerStyle(
        guideline_source_id=source.id,
        name="New Zealand-Style India Pale Ale",
        description="text we must keep",
        is_custom=False,
    )
    db_session.add(style)
    db_session.commit()
    style_id = style.id

    client.post("/refresh-beer-styles")

    status = client.get("/refresh-beer-styles/status").json()
    assert status["status"] == "failed"
    assert "no styles at all" in status["error_message"]

    db_session.expire_all()
    kept = db_session.get(models.BeerStyle, style_id)
    assert kept.description == "text we must keep"
    assert kept.source_url is None


def test_a_failing_fetch_fails_the_run(client, db_session, monkeypatch, legacy):
    import requests

    def boom(url):
        raise requests.RequestException("connection refused")

    monkeypatch.setattr(f"{MODULE}.fetch_page", boom)
    _source(db_session, "Brewers Association 2025")

    client.post("/refresh-beer-styles")

    status = client.get("/refresh-beer-styles/status").json()
    assert status["status"] == "failed"
    assert "connection refused" in status["error_message"]
