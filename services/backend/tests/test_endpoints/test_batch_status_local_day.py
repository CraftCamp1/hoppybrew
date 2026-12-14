"""A phase that starts "today" starts on the brewer's day (#604, item 5).

Entering conditioning dates the phase (``conditioning_start_date``). The
server took the day from its own clock, and the container runs in UTC, while
the app counts "days in stage" on the reader's calendar. Between local midnight
in Central Europe and midnight UTC -- one hour in winter, two in summer -- the
server's day is yesterday, so a batch moved into conditioning at 00:30 was
dated the day before and its card said "2 days" straight away.

The same mismatch made two frontend specs fail in that hour: they built
"today" from the UTC clock and the card counted from the local one.

The browser now sends its calendar day with the status change (as it already
does for ``GET /dashboard/summary?today=``), and the server uses it.
"""

from datetime import date, timedelta

import pytest

import Database.Models as models
from modules import batch_service


def _batch(client, db, status="fermenting"):
    recipe = models.Recipes(
        name="Local Day Pale",
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
    )
    db.add(recipe)
    db.commit()
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Local Day Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": "2026-12-01",
            "status": status,
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


def _start_conditioning(client, batch_id, **body):
    response = client.put(
        f"/batches/{batch_id}/status", json={"status": "conditioning", **body}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("offset", [1, -1, 0])
def test_conditioning_starts_on_the_day_the_browser_names(
    client, db_session, offset
):
    """Tomorrow by the server's clock is today east of it just after
    midnight; yesterday is today west of it in the evening."""
    batch = _batch(client, db_session)
    brewer_day = date.today() + timedelta(days=offset)

    saved = _start_conditioning(client, batch["id"], today=brewer_day.isoformat())

    assert saved["conditioning_start_date"] == brewer_day.isoformat()


def test_without_a_day_the_server_s_own_is_used(client, db_session):
    """Any caller that is not the app: unchanged."""
    batch = _batch(client, db_session)

    saved = _start_conditioning(client, batch["id"])

    assert saved["conditioning_start_date"] == date.today().isoformat()


@pytest.mark.parametrize("offset", [2, -2, 400])
def test_a_day_no_zone_could_be_on_is_not_believed(client, db_session, offset):
    """No zone is more than a day from the server's date. A browser with a
    wrong clock still changes the status (a refused transition is worse than
    a record with a gap); the phase is dated by the server's day."""
    batch = _batch(client, db_session)
    wrong = date.today() + timedelta(days=offset)

    saved = _start_conditioning(client, batch["id"], today=wrong.isoformat())

    assert saved["status"] == "conditioning"
    assert saved["conditioning_start_date"] == date.today().isoformat()


def test_a_start_date_already_recorded_is_kept(client, db_session):
    """The day only dates a phase that has no date yet."""
    batch = _batch(client, db_session)
    response = client.put(
        f"/batches/{batch['id']}", json={"conditioning_start_date": "2026-11-20"}
    )
    assert response.status_code == 200, response.text

    saved = _start_conditioning(
        client, batch["id"], today=(date.today() + timedelta(days=1)).isoformat()
    )

    assert saved["conditioning_start_date"] == "2026-11-20"


def test_something_that_is_not_a_date_is_refused(client, db_session):
    batch = _batch(client, db_session)

    response = client.put(
        f"/batches/{batch['id']}/status",
        json={"status": "conditioning", "today": "tomorrow"},
    )

    assert response.status_code == 422, response.text
    assert client.get(f"/batches/{batch['id']}").json()["status"] == "fermenting"


def test_the_service_takes_the_day(client, db_session):
    batch = _batch(client, db_session)
    row = batch_service.get_batch(db_session, batch["id"])
    brewer_day = date.today() + timedelta(days=1)

    batch_service.change_status(
        db_session, row, "conditioning", None, today=brewer_day
    )

    assert row.conditioning_start_date == brewer_day
