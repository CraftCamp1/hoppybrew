"""One timestamp strategy: aware UTC in the models, the writers and the API (#318).

What this holds down, on the SQLite suite (the migration itself, which needs a
real ``timestamptz``, is in ``tests/test_migrations/test_timestamps_utc_postgres.py``):

- every timestamp column in the models is a ``UTCDateTime``, so a new naive
  ``DateTime`` column fails here rather than on a chart;
- the type binds naive values as UTC, converts other zones to UTC, and
  returns aware UTC even from SQLite, which stores no zone;
- rows written by the application get aware UTC stamps;
- the API sends every one of them with an offset, which is what makes the
  browser draw them at the right local time;
- no runtime code goes back to ``datetime.now()`` / ``datetime.utcnow()``.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import DateTime

import Database.Models as models
from Database.timestamps import UTC, UTCDateTime, as_utc, utc_now
from database import Base

BACKEND = Path(__file__).resolve().parents[1]

# An offset at the end of an ISO 8601 string: ``Z`` or ``+00:00``.
HAS_OFFSET = re.compile(r"(Z|[+-]\d{2}:\d{2})$")
UTC_OFFSET = re.compile(r"(Z|\+00:00)$")


# --------------------------------------------------------------------------
# the models
# --------------------------------------------------------------------------


def _timestamp_columns():
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            impl = getattr(column.type, "impl", column.type)
            if isinstance(column.type, DateTime) or isinstance(impl, DateTime):
                yield table.name, column


def test_the_models_have_timestamp_columns_to_check():
    assert len(list(_timestamp_columns())) >= 105


@pytest.mark.parametrize(
    "table,column",
    [(t, c) for t, c in _timestamp_columns()],
    ids=lambda v: v if isinstance(v, str) else v.name,
)
def test_every_timestamp_column_is_aware_utc(table, column):
    """A plain ``DateTime`` column -- naive or not -- is how #318 started."""
    assert isinstance(column.type, UTCDateTime), f"{table}.{column.name}"
    assert column.type.impl.timezone is True


def test_no_python_default_is_a_naive_clock():
    for table, column in _timestamp_columns():
        for clock in (column.default, column.onupdate):
            fn = getattr(clock, "arg", None)
            if callable(fn):
                assert fn not in (datetime.now, datetime.utcnow), f"{table}.{column.name}"


# --------------------------------------------------------------------------
# the type
# --------------------------------------------------------------------------


def test_as_utc():
    naive = datetime(2026, 12, 6, 10, 0)
    assert as_utc(naive) == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    oslo_winter = timezone(timedelta(hours=1))
    aware = datetime(2026, 12, 6, 11, 0, tzinfo=oslo_winter)
    assert as_utc(aware) == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert as_utc(aware).utcoffset() == timedelta(0)
    assert as_utc(None) is None


def test_utc_now_is_aware_utc():
    now = utc_now()
    assert now.utcoffset() == timedelta(0)
    assert abs(now - datetime.now(timezone.utc)) < timedelta(seconds=5)


def test_bind_and_result_processing():
    t = UTCDateTime()
    plus_two = timezone(timedelta(hours=2))
    assert t.process_bind_param(datetime(2026, 7, 1, 12, 0), None) == datetime(
        2026, 7, 1, 12, 0, tzinfo=UTC
    )
    bound = t.process_bind_param(datetime(2026, 7, 1, 14, 0, tzinfo=plus_two), None)
    assert bound == datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert bound.utcoffset() == timedelta(0)
    # A day, as a filter compares one: midnight UTC, as PostgreSQL read it
    # when the column was naive and the server ran in UTC.
    assert t.process_bind_param(date(2026, 7, 1), None) == datetime(
        2026, 7, 1, tzinfo=UTC
    )
    assert t.process_bind_param(None, None) is None
    # SQLite hands back naive values; they are UTC.
    assert t.process_result_value(datetime(2026, 7, 1, 12, 0), None) == datetime(
        2026, 7, 1, 12, 0, tzinfo=UTC
    )


def test_an_aware_value_in_another_zone_is_stored_as_its_instant(db_session):
    plus_two = timezone(timedelta(hours=2))
    row = models.BatchWorkflowHistory(
        batch_id=_batch(db_session).id,
        from_status=None,
        to_status="planning",
        changed_at=datetime(2026, 7, 1, 14, 0, tzinfo=plus_two),
    )
    db_session.add(row)
    db_session.commit()
    db_session.expire_all()
    stored = db_session.get(models.BatchWorkflowHistory, row.id).changed_at
    assert stored == datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert stored.tzinfo is UTC


# --------------------------------------------------------------------------
# rows the application writes
# --------------------------------------------------------------------------


def _batch(db_session):
    recipe = models.Recipes(
        name="UTC IPA", version=1, type="All Grain", brewer="T",
        batch_size=20.0, boil_size=25.0, boil_time=60,
    )
    db_session.add(recipe)
    db_session.commit()
    batch = models.Batches(
        recipe_id=recipe.id, batch_name="UTC", batch_number=1, batch_size=20.0,
        brewer="T", brew_date=datetime(2026, 12, 6, 9, 0, tzinfo=UTC),
    )
    db_session.add(batch)
    db_session.commit()
    return batch


def _create_batch_via_api(client, db_session):
    response = client.post(
        "/recipes",
        json={
            "name": "Stamped", "version": 1, "type": "Ale", "brewer": "T",
            "batch_size": 20.0, "boil_size": 25.0, "boil_time": 60,
        },
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/batches",
        json={
            "recipe_id": response.json()["id"],
            "batch_name": "Stamped batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "T",
            "brew_date": "2026-12-06T09:00:00Z",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _assert_recent_utc(value, before):
    assert value.tzinfo is not None and value.utcoffset() == timedelta(0)
    assert before - timedelta(seconds=1) <= value <= utc_now() + timedelta(seconds=1)


def test_new_rows_get_aware_utc_stamps(client, db_session):
    before = utc_now()
    batch = _create_batch_via_api(client, db_session)
    response = client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})
    assert response.status_code == 200, response.text

    db_session.expire_all()
    row = db_session.get(models.Batches, batch["id"])
    _assert_recent_utc(row.created_at, before)
    _assert_recent_utc(row.updated_at, before)
    assert row.brew_date == datetime(2026, 12, 6, 9, 0, tzinfo=UTC)

    history = (
        db_session.query(models.BatchWorkflowHistory)
        .filter_by(batch_id=batch["id"])
        .all()
    )
    assert len(history) == 2
    for entry in history:
        _assert_recent_utc(entry.changed_at, before)


def test_model_defaults_are_aware_utc(db_session):
    before = utc_now()
    batch = _batch(db_session)
    log = models.BatchLogs(batch_id=batch.id, activity="pitched")
    db_session.add(log)
    db_session.commit()
    db_session.expire_all()
    _assert_recent_utc(db_session.get(models.Batches, batch.id).created_at, before)
    _assert_recent_utc(db_session.get(models.BatchLogs, log.id).timestamp, before)


# --------------------------------------------------------------------------
# what the API sends
# --------------------------------------------------------------------------


def test_api_timestamps_carry_an_offset(client, db_session):
    batch = _create_batch_via_api(client, db_session)
    client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})

    body = client.get(f"/batches/{batch['id']}").json()
    for field in ("created_at", "updated_at", "brew_date"):
        assert UTC_OFFSET.search(body[field]), (field, body[field])
    assert body["brew_date"].startswith("2026-12-06T09:00:00")

    workflow = client.get(f"/batches/{batch['id']}/workflow").json()
    assert workflow
    for entry in workflow:
        assert UTC_OFFSET.search(entry["changed_at"]), entry


def test_an_offset_free_input_is_read_as_utc_and_sent_back_with_one(client, db_session):
    """What an old client sends is still understood, and answered with a zone."""
    batch = _create_batch_via_api(client, db_session)
    response = client.put(
        f"/batches/{batch['id']}", json={"brew_date": "2026-07-01T10:30:00"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["brew_date"] in (
        "2026-07-01T10:30:00Z",
        "2026-07-01T10:30:00+00:00",
    )
    response = client.put(
        f"/batches/{batch['id']}", json={"brew_date": "2026-07-01T12:30:00+02:00"}
    )
    assert response.status_code == 200, response.text
    assert HAS_OFFSET.search(response.json()["brew_date"])
    assert response.json()["brew_date"].startswith("2026-07-01T10:30:00")


# --------------------------------------------------------------------------
# the code
# --------------------------------------------------------------------------

# Runtime code that may still read a naive clock, and why. May only shrink.
NAIVE_CLOCK_ALLOWED: dict = {}

# ``datetime.now()``, ``datetime.utcnow()``, or ``fromtimestamp`` with no ``tz=``.
NAIVE_CLOCK = re.compile(r"datetime\.(utcnow\(|now\(\s*\))|fromtimestamp\((?!.*\btz=)")


def test_runtime_code_does_not_use_a_naive_clock():
    found = {}
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).as_posix()
        if rel.startswith(("tests/", "migrations/")) or "/site-packages/" in rel:
            continue
        hits = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if NAIVE_CLOCK.search(line) and not line.lstrip().startswith("#")
            and "``" not in line
        ]
        if hits:
            found[rel] = len(hits)
    assert found == NAIVE_CLOCK_ALLOWED
