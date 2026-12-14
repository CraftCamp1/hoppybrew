"""Regression tests for #304: the beer-style refresh must upsert, not append.

Before the fix every POST /refresh-beer-styles appended the full scraped set to
``style_guidelines`` again (prod held 336 rows for 168 categories after two
runs), and the run reported ``imported_count`` from the wrong table.
"""

from pathlib import Path

from Database.Models import StyleGuidelines
from api.scripts import beer_styles_processing as bsp

_FIXTURE_PAGE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "ba_styles_2026.html"
).read_text(encoding="utf-8")


def _styles(*names, color="Pale"):
    return [{"category": n, "color": color, "block_heading": "Ales"} for n in names]


def test_store_in_db_twice_does_not_duplicate(db_session):
    bsp.store_in_db(_styles("American IPA", "Pilsener"))
    bsp.store_in_db(_styles("American IPA", "Pilsener"))
    db_session.expire_all()
    assert db_session.query(StyleGuidelines).count() == 2


def test_store_in_db_updates_existing_row(db_session):
    bsp.store_in_db(_styles("Porter", color="Brown"))
    result = bsp.store_in_db(_styles("Porter", color="Black"))
    db_session.expire_all()
    rows = db_session.query(StyleGuidelines).filter_by(category="Porter").all()
    assert len(rows) == 1
    assert rows[0].color == "Black"
    assert result == {"inserted": 0, "updated": 1}


def test_store_in_db_dedupes_within_one_scrape(db_session):
    result = bsp.store_in_db(_styles("Stout", "Stout"))
    db_session.expire_all()
    assert db_session.query(StyleGuidelines).filter_by(category="Stout").count() == 1
    assert result["inserted"] == 1


def test_refresh_keeps_style_guidelines_deduped_across_runs(
    client, db_session, monkeypatch
):
    """#304's regression, under #438's refresh.

    This used to assert that the run row's ``imported_count`` and
    ``total_count`` came from ``style_guidelines``. Since #438 they describe
    ``beer_styles`` instead - the table the Beer Styles page actually reads,
    and the reason the button looked like it did nothing - and
    ``test_style_refresh_endpoint.py`` covers them there.

    What is still worth pinning here is #304's own fault: pressing Refresh
    twice must not append the whole scraped set to ``style_guidelines`` again.
    Live held 336 rows for 168 categories after two runs.
    """
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing.scrape_and_process_beer_styles",
        lambda html=None: bsp.store_in_db(_styles("Kolsch", "Helles")),
    )
    # The refresh fetches the guideline pages now; no test may reach the net.
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing.fetch_page",
        lambda url: _FIXTURE_PAGE,
    )

    client.post("/refresh-beer-styles")
    assert client.get("/refresh-beer-styles/status").json()["status"] == "success"
    db_session.expire_all()
    assert db_session.query(StyleGuidelines).count() == 2

    client.post("/refresh-beer-styles")
    db_session.expire_all()
    assert db_session.query(StyleGuidelines).count() == 2


def test_scrape_url_has_no_whitespace():
    assert bsp.BA_STYLES_URL.startswith("https://")
    assert not any(ch.isspace() for ch in bsp.BA_STYLES_URL)
