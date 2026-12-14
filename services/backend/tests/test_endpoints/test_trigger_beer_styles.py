"""The Refresh button queues a run and the background task completes it."""

from pathlib import Path

_FIXTURE_PAGE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "ba_styles_2026.html"
).read_text(encoding="utf-8")


def test_trigger_beer_styles_runs_background_task(client, monkeypatch):
    calls = {"count": 0}

    def fake_scrape(html=None):
        calls["count"] += 1

    # The run fetches the guideline pages since #438; stub both that and the
    # legacy style_guidelines scrape so no test reaches the network.
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing.scrape_and_process_beer_styles",
        fake_scrape,
    )
    monkeypatch.setattr(
        "api.endpoints.trigger_beer_styles_processing.fetch_page",
        lambda url: _FIXTURE_PAGE,
    )

    response = client.post("/refresh-beer-styles")
    assert response.status_code == 200
    response_data = response.json()
    assert "message" in response_data
    assert "task_id" in response_data  # Task ID is now returned
    assert calls["count"] == 1
