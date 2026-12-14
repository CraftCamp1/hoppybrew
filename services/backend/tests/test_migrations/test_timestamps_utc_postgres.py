"""What ``0083_timestamps_utc`` does to a PostgreSQL schema and its rows (#318).

``0083`` turns the 70 naive timestamp columns into ``timestamptz``. What a
review cannot see by reading it, and what is held down here on a real server:

- afterwards there is no naive timestamp column left, and the downgrade puts
  back exactly the 70 there were;
- every naive value keeps its wall clock *as a UTC instant* -- the zone the
  live evidence says they were written in (see the revision's docstring);
- a column only the database clock writes is read in the server's own
  ``TimeZone``, so on a server running in ``Europe/Berlin`` its rows keep
  the instant they were written at, while the application's UTC columns are
  still read as UTC;
- the columns that were already aware (fermentation readings, timeline notes)
  do not move, so a brew day's readings, notes and status changes keep their
  instants and their order;
- the downgrade returns every row's original wall clock, byte for byte;
- a second run, and a run over a half-converted database, are harmless;
- rows written afterwards are stamped aware.

SQLite cannot show any of it: it has no ``timestamptz`` and no session zone.
Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #318 "
    "timestamp migration tests",
)

UTC_REV = "0083_timestamps_utc"
PREVIOUS_HEAD = "0082_brew_day_volumes"
CHAIN_HEAD = chain_head()

AWARE = "timestamp with time zone"
NAIVE = "timestamp without time zone"

UTC = timezone.utc


def _new_database(timezone_name=None):
    admin_url = make_url(POSTGRES_URL)
    name = "hb_utc_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
        if timezone_name:
            conn.execute(
                text('ALTER DATABASE "%s" SET timezone TO \'%s\'' % (name, timezone_name))
            )
    engine = create_engine(admin_url.set(database=name))

    def drop():
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            conn.execute(text('DROP DATABASE IF EXISTS "%s"' % name))
        admin.dispose()

    return engine, drop


@pytest.fixture
def pg_engine():
    engine, drop = _new_database()
    try:
        yield engine
    finally:
        drop()


@pytest.fixture
def cet_engine():
    engine, drop = _new_database("Europe/Berlin")
    try:
        yield engine
    finally:
        drop()


def _alembic(engine, command_name, revision):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(backend / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _version(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _type_counts(engine):
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT data_type, count(*) FROM information_schema.columns "
                "WHERE table_schema = 'public' AND data_type LIKE 'timestamp%' "
                "GROUP BY data_type"
            )
        ).all()
    return {data_type: count for data_type, count in rows}


def _naive_columns(engine):
    with engine.connect() as conn:
        return {
            (t, c)
            for t, c in conn.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND data_type = :naive"
                ),
                {"naive": NAIVE},
            )
        }


def _checksum(engine):
    """Every row of every table that has a timestamp column, as text."""
    with engine.connect() as conn:
        tables = [
            t
            for (t,) in conn.execute(
                text(
                    "SELECT DISTINCT table_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND data_type LIKE 'timestamp%' "
                    "ORDER BY 1"
                )
            )
        ]
        return {
            t: conn.execute(
                text(
                    'SELECT count(*), md5(coalesce(string_agg(to_jsonb(x)::text, \'\' '
                    'ORDER BY to_jsonb(x)::text), \'\')) FROM "%s" x' % t
                )
            ).one()
            for t in tables
        }


def _seed(conn):
    """A brew day as live has it: naive app stamps beside aware readings and notes."""
    recipe_id = conn.execute(
        text("INSERT INTO recipes (name, is_batch) VALUES ('Brew day', true) RETURNING id")
    ).scalar()
    batch_id = conn.execute(
        text(
            "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, "
            "status, brewer, brew_date, created_at, updated_at) VALUES "
            "(:r, 'Batch 34', 34, 20, 'fermenting', 'Brewer', "
            "'2026-07-14 22:00:00', '2026-04-21 19:38:28.547804', "
            "'2026-12-07 19:48:41.013969') RETURNING id"
        ),
        {"r": recipe_id},
    ).scalar()
    conn.execute(
        text(
            "INSERT INTO batch_workflow_history (batch_id, from_status, to_status, "
            "changed_at) VALUES (:b, 'brewing', 'fermenting', "
            "'2026-12-07 09:38:04.806318')"
        ),
        {"b": batch_id},
    )
    conn.execute(
        text(
            "INSERT INTO batch_annotations (batch_id, starts_at, kind, title, source) "
            "VALUES (:b, '2026-12-07 09:20:00+00', 'setup', 'Heat belt on', 'user')"
        ),
        {"b": batch_id},
    )
    conn.execute(
        text(
            "INSERT INTO fermentation_readings (batch_id, timestamp, gravity, "
            "created_at) VALUES (:b, '2026-12-07 09:50:00+00', 1.060, "
            "'2026-12-07 09:50:00+00')"
        ),
        {"b": batch_id},
    )
    conn.execute(
        text(
            "INSERT INTO wanted_items (custom_name, quantity, created_at, updated_at, "
            "received_at) VALUES ('Malt', 5, '2026-06-09 08:45:36.830432', "
            "'2026-06-09 08:45:36.959664', '2026-06-09 08:45:36.970894')"
        )
    )
    return batch_id


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        _seed(conn)
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0083`` follows ``0082`` directly, with nothing wedged in.

    This was the head tripwire until ``0084_image_refresh_attempt`` (#536)
    went on top; the tripwire now lives in ``test_image_refresh_attempt_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, UTC_REV]
    assert revisions.index(UTC_REV) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_no_naive_timestamp_is_left_and_the_downgrade_restores_all_70(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    before = _naive_columns(pg_engine)
    assert len(before) == 70
    assert _type_counts(pg_engine) == {NAIVE: 70, AWARE: 35}

    _alembic(pg_engine, "upgrade", UTC_REV)
    assert _naive_columns(pg_engine) == set()
    assert _type_counts(pg_engine) == {AWARE: 105}
    assert _version(pg_engine) == UTC_REV

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _naive_columns(pg_engine) == before
    assert _type_counts(pg_engine) == {NAIVE: 70, AWARE: 35}


# --------------------------------------------------------------------------
# the rows
# --------------------------------------------------------------------------


def _row(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).one()


def test_every_naive_value_becomes_that_wall_clock_in_utc(seeded):
    _alembic(seeded, "upgrade", UTC_REV)

    brew_date, created_at, updated_at = _row(
        seeded, "SELECT brew_date, created_at, updated_at FROM batches"
    )
    # The importer's local midnight (CEST), now an instant: 15 July locally.
    assert brew_date == datetime(2026, 7, 14, 22, 0, tzinfo=UTC)
    assert created_at == datetime(2026, 4, 21, 19, 38, 28, 547804, tzinfo=UTC)
    assert updated_at == datetime(2026, 12, 7, 19, 48, 41, 13969, tzinfo=UTC)

    (changed_at,) = _row(seeded, "SELECT changed_at FROM batch_workflow_history")
    assert changed_at == datetime(2026, 12, 7, 9, 38, 4, 806318, tzinfo=UTC)

    created, updated, received = _row(
        seeded, "SELECT created_at, updated_at, received_at FROM wanted_items"
    )
    assert created == datetime(2026, 6, 9, 8, 45, 36, 830432, tzinfo=UTC)
    assert updated == datetime(2026, 6, 9, 8, 45, 36, 959664, tzinfo=UTC)
    assert received == datetime(2026, 6, 9, 8, 45, 36, 970894, tzinfo=UTC)


def test_the_aware_columns_do_not_move_and_the_brew_day_keeps_its_order(seeded):
    def aware(engine):
        with engine.connect() as conn:
            return (
                conn.execute(text("SELECT starts_at, created_at FROM batch_annotations")).one(),
                conn.execute(text("SELECT timestamp, created_at FROM fermentation_readings")).one(),
            )

    before = aware(seeded)
    _alembic(seeded, "upgrade", UTC_REV)
    assert aware(seeded) == before

    with seeded.connect() as conn:
        timeline = conn.execute(
            text(
                "SELECT what FROM ("
                " SELECT 'note' AS what, starts_at AS at FROM batch_annotations"
                " UNION ALL SELECT 'status', changed_at FROM batch_workflow_history"
                " UNION ALL SELECT 'reading', timestamp FROM fermentation_readings"
                ") t ORDER BY at"
            )
        ).scalars().all()
    # 09:20 note, 09:38 status change, 09:50 reading -- all UTC. Before the
    # upgrade the browser read the naive status change as local time and drew
    # it at 08:38 UTC, ahead of the note.
    assert timeline == ["note", "status", "reading"]


def test_the_downgrade_returns_every_original_wall_clock(seeded):
    before = _checksum(seeded)
    assert before["batches"][0] == 1

    _alembic(seeded, "upgrade", UTC_REV)
    after_upgrade = _checksum(seeded)
    assert {t: n for t, (n, _) in after_upgrade.items()} == {
        t: n for t, (n, _) in before.items()
    }

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _checksum(seeded) == before


# --------------------------------------------------------------------------
# the zone each column is read in
# --------------------------------------------------------------------------


def test_on_a_server_not_in_utc_each_column_keeps_the_instant_it_was_written(
    cet_engine,
):
    """``water.created_at`` is ``now()`` rendered in the server's zone;
    ``batches.created_at`` is the app's UTC clock. Both come out as instants."""
    engine = cet_engine
    _alembic(engine, "upgrade", PREVIOUS_HEAD)
    with engine.begin() as conn:
        assert conn.execute(text("SHOW timezone")).scalar() == "Europe/Berlin"
        _seed(conn)
        conn.execute(
            text(
                "INSERT INTO water (name, profile_type, calcium, magnesium, sodium, "
                "chloride, sulfate, bicarbonate, is_default, is_custom) VALUES "
                "('Tap', 'source', 0, 0, 0, 0, 0, 0, false, true)"
            )
        )
        written_at = conn.execute(text("SELECT now()")).scalar()
        naive = conn.execute(
            text("SELECT created_at FROM water WHERE name = 'Tap'")
        ).scalar()
    # The database clock really wrote a local wall clock here.
    assert naive != written_at.astimezone(UTC).replace(tzinfo=None)
    before = _checksum(engine)

    _alembic(engine, "upgrade", UTC_REV)

    (created_at,) = _row(engine, "SELECT created_at FROM water WHERE name = 'Tap'")
    assert created_at == written_at
    (batch_created,) = _row(engine, "SELECT created_at FROM batches")
    assert batch_created == datetime(2026, 4, 21, 19, 38, 28, 547804, tzinfo=UTC)

    # And back to the wall clocks it started from, in both groups.
    _alembic(engine, "downgrade", PREVIOUS_HEAD)
    assert _checksum(engine) == before


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_moves_nothing_even_off_utc(cet_engine):
    engine = cet_engine
    _alembic(engine, "upgrade", PREVIOUS_HEAD)
    with engine.begin() as conn:
        _seed(conn)
    _alembic(engine, "upgrade", UTC_REV)
    first = _checksum(engine)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )

    _alembic(engine, "upgrade", UTC_REV)

    assert _checksum(engine) == first
    assert _version(engine) == UTC_REV


def test_a_half_converted_database_is_finished(seeded):
    """One table converted by hand, as after an interrupted manual attempt."""
    with seeded.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE batches ALTER COLUMN created_at TYPE timestamptz "
                "USING created_at AT TIME ZONE 'UTC'"
            )
        )

    _alembic(seeded, "upgrade", UTC_REV)

    assert _naive_columns(seeded) == set()
    (created_at,) = _row(seeded, "SELECT created_at FROM batches")
    assert created_at == datetime(2026, 4, 21, 19, 38, 28, 547804, tzinfo=UTC)


# --------------------------------------------------------------------------
# rows written afterwards
# --------------------------------------------------------------------------


def test_a_row_written_after_the_upgrade_is_stamped_aware(seeded):
    _alembic(seeded, "upgrade", UTC_REV)
    with seeded.begin() as conn:
        conn.execute(text("INSERT INTO wanted_items (custom_name, quantity) VALUES ('Hops', 1)"))
        now = conn.execute(text("SELECT now()")).scalar()
    created_at, updated_at = _row(
        seeded, "SELECT created_at, updated_at FROM wanted_items WHERE custom_name = 'Hops'"
    )
    assert created_at == now and updated_at == now
    assert created_at.tzinfo is not None


def test_the_orm_writes_and_reads_aware_utc_on_postgres(seeded):
    """``UTCDateTime`` over psycopg: a naive Python value is read as UTC, an
    aware one keeps its instant, and both come back aware UTC."""
    from sqlalchemy.orm import Session

    import Database.Models as models

    # The ORM maps the newest schema (later migrations add batch columns),
    # so the database goes to the head of the chain, past 0083.
    _alembic(seeded, "upgrade", CHAIN_HEAD)
    with Session(seeded) as session:
        batch = session.query(models.Batches).one()
        batch.updated_at = datetime(2026, 12, 9, 12, 0)  # naive: UTC
        session.add(
            models.BatchWorkflowHistory(
                batch_id=batch.id,
                to_status="conditioning",
                changed_at=datetime.fromisoformat("2026-12-09T13:00:00+01:00"),
            )
        )
        session.commit()
    with Session(seeded) as session:
        batch = session.query(models.Batches).one()
        assert batch.updated_at == datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
        assert batch.updated_at.utcoffset().total_seconds() == 0
        latest = (
            session.query(models.BatchWorkflowHistory)
            .order_by(models.BatchWorkflowHistory.changed_at.desc())
            .first()
        )
        assert latest.to_status == "conditioning"
        assert latest.changed_at == datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
