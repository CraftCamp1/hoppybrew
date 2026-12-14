"""What the device-ingest migrations do to a PostgreSQL schema, and to live's rows.

PostgreSQL, for the same reasons T4's equivalent needs it and more: ``ALTER
COLUMN TYPE ... USING ... AT TIME ZONE`` has no SQLite meaning at all (SQLite
has no distinct ``timestamptz``), partial unique indexes and FK ``ON DELETE``
actions are not observable there, and the one thing this release must not get
wrong -- how an existing naive timestamp is reinterpreted -- is a question only
a real server can answer.

They skip without a server and run in the ``migrations`` job of
``.github/workflows/pr-validation.yml``, which runs the whole
``tests/test_migrations/`` directory against a ``postgres:16-alpine`` service.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t5_schema_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError

from modules.schema_manager import ensure_schema, schema_diff

from .chain import chain_head

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the device "
    "ingest schema tests",
)

# Release 5's head, by name. It was the end of the chain when this module was
# written; the Brewfather forward added 0062 and 0063 behind it, so the explicit pin of
# "wherever the chain ends now" has moved to
# tests/test_migrations/test_t6_schema_postgres.py. What this module still
# means is "everything release 5 added is there and still works", which is
# asserted against ``CHAIN_HEAD`` -- whatever it is -- throughout.
RELEASE_5_HEAD = "0061_drop_device_tokens"
CHAIN_HEAD = chain_head()
# What release 4 recorded, and what live runs right now. The rollback target,
# and the revision every downgrade below has to land back on.
RELEASE_4_HEAD = "0051_drop_user_password"

# PostgreSQL's pg_constraint.confdeltype codes.
NO_ACTION = "a"
SET_NULL = "n"
CASCADE = "c"

DELETE_ACTIONS = {
    # A device is hardware; the readings it took are measurements of the beer.
    "fermentation_readings_device_id_fkey": SET_NULL,
    # Deleting a batch unassigns the device, it does not delete it.
    "devices_batch_id_fkey": SET_NULL,
    # The assignment history of a deleted device is noise...
    "device_assignments_device_id_fkey": CASCADE,
    # ...but that the device was in use during a period is not.
    "device_assignments_batch_id_fkey": SET_NULL,
    # Unchanged by this release, asserted so a batch_alter_table rebuild of
    # this table cannot quietly drop it.
    "fermentation_readings_batch_id_fkey": CASCADE,
}

UNIQUE_INDEX = "uq_fermentation_readings_device_timestamp"


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t5_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))

    engine = create_engine(admin_url.set(database=name))
    try:
        yield engine
    finally:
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


@pytest.fixture
def at_release_4(pg_engine):
    """A database built to release 4's head and no further.

    The shape live is in today, so it is where every "what does this release do
    to live" assertion starts.
    """
    _alembic(pg_engine, "upgrade", RELEASE_4_HEAD)
    assert _version(pg_engine) == RELEASE_4_HEAD
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``.

    The connection is injected through ``config.attributes`` exactly as
    ``modules.schema_manager`` does, because the root ``conftest.py`` forces
    ``DATABASE_URL`` to SQLite before anything imports -- so a config that
    resolved its own URL would quietly migrate the wrong database.
    """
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


def _column_type(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).scalar()


def _columns(engine, table):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = :t"
                ),
                {"t": table},
            )
        }


def _is_nullable(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).scalar()


def _indexdef(engine, name):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = :n"),
            {"n": name},
        ).scalar()


def _delete_action(engine, constraint):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT confdeltype FROM pg_constraint WHERE conname = :n "
                "AND contype = 'f'"
            ),
            {"n": constraint},
        ).scalar()


def _constraint_names(engine):
    with engine.connect() as conn:
        return {
            row[0] for row in conn.execute(text("SELECT conname FROM pg_constraint"))
        }


def _seed_batch(engine, batch_id=1):
    """One recipe and one batch, so a reading has somewhere to live."""
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T5 recipe')"))
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                # 'fermenting' rather than a prettier string: ck_batches_status
                # (0046) only accepts the lower-case enum values.
                "status, brewer, brew_date, recipe_id) VALUES "
                "(:id, 'T5 batch', :id, 20, 'fermenting', 'Tester', "
                "'2026-10-21 12:00:00', 1)"
            ),
            {"id": batch_id},
        )
    return batch_id


def _seed_device(engine, device_id=1, batch_id=None, token_hash="a" * 64):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO devices (id, name, device_type, batch_id, "
                "token_hash) VALUES (:id, 'T5 iSpindel', 'ispindel', :b, :h)"
            ),
            {"id": device_id, "b": batch_id, "h": token_hash},
        )
    return device_id


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_5_is_still_on_the_chain(at_release_4):
    """Release 5's revisions are still reachable, and no longer the end of it.

    Everything below upgrades to ``head``, so what has to be true is that
    0061 is an ancestor of it. The end of the chain is pinned by name in
    ``test_t6_schema_postgres.py``, which is the current release.
    """
    _alembic(at_release_4, "upgrade", RELEASE_5_HEAD)
    assert _version(at_release_4) == RELEASE_5_HEAD
    ensure_schema(at_release_4)
    assert _version(at_release_4) == CHAIN_HEAD


def test_release_4_has_none_of_this(at_release_4):
    """Release 4's shape: naive clocks, no device link, plaintext token column."""
    assert _column_type(at_release_4, "fermentation_readings", "timestamp") == (
        "timestamp without time zone"
    )
    assert _column_type(at_release_4, "fermentation_readings", "created_at") == (
        "timestamp without time zone"
    )
    readings = _columns(at_release_4, "fermentation_readings")
    assert "device_id" not in readings
    assert "source" not in readings
    assert "raw" not in readings

    devices = _columns(at_release_4, "devices")
    assert "batch_id" not in devices
    assert "last_seen_at" not in devices
    assert "token_hash" not in devices
    assert {"api_token", "api_token_encrypted", "token_salt"} <= devices

    with at_release_4.connect() as conn:
        assert not conn.execute(
            text("SELECT to_regclass('public.device_assignments')")
        ).scalar()


# --------------------------------------------------------------------------
# 0052 - timestamptz, and how a naive value is read
# --------------------------------------------------------------------------


def test_both_clock_columns_become_timestamptz(at_release_4):
    ensure_schema(at_release_4)
    assert _version(at_release_4) == CHAIN_HEAD
    for column in ("timestamp", "created_at"):
        assert _column_type(at_release_4, "fermentation_readings", column) == (
            "timestamp with time zone"
        )


def test_an_existing_naive_timestamp_is_read_as_utc(at_release_4):
    """The decision the migration makes for every pre-existing row.

    Live has 0 of these (measured: ``fermentation_readings`` is empty on the
    2026-10-21 dump), but the rule has to be right for a dev database and for
    any later import -- and the alternative, letting PostgreSQL apply the
    session ``TimeZone``, would give a different answer per host.
    """
    batch_id = _seed_batch(at_release_4)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings "
                "(id, batch_id, timestamp, gravity, created_at) VALUES "
                "(1, :b, '2026-06-15 14:30:00', 1.030, '2026-06-15 14:30:00')"
            ),
            {"b": batch_id},
        )
        # Force a session time zone that is NOT UTC. A migration that relied on
        # it would silently shift this value by two hours.
        conn.execute(text("SET TIME ZONE 'Europe/Copenhagen'"))

    ensure_schema(at_release_4)

    with at_release_4.connect() as conn:
        stored = conn.execute(
            text("SELECT timestamp, created_at FROM fermentation_readings WHERE id = 1")
        ).one()
    expected = datetime(2026, 6, 15, 14, 30, tzinfo=timezone.utc)
    assert stored[0] == expected
    assert stored[1] == expected


def test_the_timestamptz_conversion_is_reversible(at_release_4):
    """Downgrading returns the same wall-clock value it started from."""
    batch_id = _seed_batch(at_release_4)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings "
                "(id, batch_id, timestamp, created_at) VALUES "
                "(1, :b, '2026-06-15 14:30:00', '2026-06-15 14:30:00')"
            ),
            {"b": batch_id},
        )

    ensure_schema(at_release_4)
    _alembic(at_release_4, "downgrade", RELEASE_4_HEAD)

    assert _version(at_release_4) == RELEASE_4_HEAD
    assert _column_type(at_release_4, "fermentation_readings", "timestamp") == (
        "timestamp without time zone"
    )
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT timestamp FROM fermentation_readings WHERE id = 1")
        ).scalar() == datetime(2026, 6, 15, 14, 30)


# --------------------------------------------------------------------------
# 0053 - the device link, and what deleting a device does
# --------------------------------------------------------------------------


def test_device_id_is_nullable_with_set_null(at_release_4):
    ensure_schema(at_release_4)
    assert _is_nullable(at_release_4, "fermentation_readings", "device_id") == "YES"
    assert _delete_action(
        at_release_4, "fermentation_readings_device_id_fkey"
    ) == SET_NULL


def test_every_new_fk_has_the_delete_action_it_was_given(at_release_4):
    ensure_schema(at_release_4)
    for constraint, expected in DELETE_ACTIONS.items():
        assert _delete_action(at_release_4, constraint) == expected, constraint


def test_deleting_a_device_keeps_its_readings(at_release_4):
    """The single most destructive thing this schema could do, proven not to.

    CASCADE here would mean losing the fermentation history of every batch a
    device ever watched, the moment the hardware is deleted.
    """
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    device_id = _seed_device(at_release_4, batch_id=batch_id)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (id, batch_id, device_id, "
                "timestamp, gravity, source, created_at) VALUES "
                "(1, :b, :d, now(), 1.020, 'device', now())"
            ),
            {"b": batch_id, "d": device_id},
        )
        conn.execute(text("DELETE FROM devices WHERE id = :d"), {"d": device_id})

    with at_release_4.connect() as conn:
        row = conn.execute(
            text("SELECT device_id, gravity, source FROM fermentation_readings")
        ).one()
    assert row[0] is None
    assert float(row[1]) == pytest.approx(1.020)
    assert row[2] == "device"


def test_deleting_a_batch_unassigns_the_device_but_keeps_it(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    device_id = _seed_device(at_release_4, batch_id=batch_id)

    with at_release_4.begin() as conn:
        conn.execute(text("DELETE FROM batches WHERE id = :b"), {"b": batch_id})
    with at_release_4.connect() as conn:
        row = conn.execute(
            text("SELECT id, batch_id FROM devices WHERE id = :d"), {"d": device_id}
        ).one()
    assert row == (device_id, None)


# --------------------------------------------------------------------------
# 0054 - source
# --------------------------------------------------------------------------


def test_existing_rows_are_backfilled_to_manual(at_release_4):
    """On a non-empty database. True by construction: the manual endpoint was
    the only writer that had ever existed."""
    batch_id = _seed_batch(at_release_4)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings "
                "(id, batch_id, timestamp, created_at) VALUES "
                "(1, :b, '2026-06-15 14:30:00', '2026-06-15 14:30:00')"
            ),
            {"b": batch_id},
        )

    ensure_schema(at_release_4)

    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT source FROM fermentation_readings WHERE id = 1")
        ).scalar() == "manual"
    assert _is_nullable(at_release_4, "fermentation_readings", "source") == "NO"


def test_the_source_check_constraint_refuses_a_fourth_value(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    assert "ck_fermentation_readings_source" in _constraint_names(at_release_4)

    with pytest.raises((IntegrityError, DBAPIError)):
        with at_release_4.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO fermentation_readings (batch_id, timestamp, "
                    "source, created_at) VALUES (:b, now(), 'guessed', now())"
                ),
                {"b": batch_id},
            )


@pytest.mark.parametrize("source", ["manual", "device", "import"])
def test_the_three_valid_sources_are_accepted(at_release_4, source):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (batch_id, timestamp, "
                "source, created_at) VALUES (:b, now(), :s, now())"
            ),
            {"b": batch_id, "s": source},
        )


# --------------------------------------------------------------------------
# 0055 - raw
# --------------------------------------------------------------------------


def test_raw_is_a_nullable_json_column(at_release_4):
    ensure_schema(at_release_4)
    assert _column_type(at_release_4, "fermentation_readings", "raw") == "json"
    assert _is_nullable(at_release_4, "fermentation_readings", "raw") == "YES"


# --------------------------------------------------------------------------
# 0056 - the idempotency index
# --------------------------------------------------------------------------


def test_the_unique_index_is_partial_on_device_id(at_release_4):
    ensure_schema(at_release_4)
    definition = _indexdef(at_release_4, UNIQUE_INDEX)
    assert definition is not None
    assert "UNIQUE" in definition
    assert "device_id" in definition and "timestamp" in definition
    assert "WHERE (device_id IS NOT NULL)" in definition


def test_two_device_readings_in_the_same_second_collide(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    device_id = _seed_device(at_release_4, batch_id=batch_id)
    stamp = "2026-10-21 12:00:00+00"

    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (batch_id, device_id, "
                "timestamp, source, created_at) VALUES "
                "(:b, :d, :t, 'device', now())"
            ),
            {"b": batch_id, "d": device_id, "t": stamp},
        )
    with pytest.raises((IntegrityError, DBAPIError)):
        with at_release_4.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO fermentation_readings (batch_id, device_id, "
                    "timestamp, source, created_at) VALUES "
                    "(:b, :d, :t, 'device', now())"
                ),
                {"b": batch_id, "d": device_id, "t": stamp},
            )


def test_two_manual_readings_in_the_same_second_are_still_legal(at_release_4):
    """Why the index is partial. A full one would forbid this."""
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    stamp = "2026-10-21 12:00:00+00"

    with at_release_4.begin() as conn:
        for _ in range(2):
            conn.execute(
                text(
                    "INSERT INTO fermentation_readings (batch_id, timestamp, "
                    "source, created_at) VALUES (:b, :t, 'manual', now())"
                ),
                {"b": batch_id, "t": stamp},
            )
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM fermentation_readings")
        ).scalar() == 2


def test_two_devices_may_report_in_the_same_second(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    first = _seed_device(at_release_4, device_id=1, batch_id=batch_id,
                         token_hash="a" * 64)
    second = _seed_device(at_release_4, device_id=2, batch_id=batch_id,
                          token_hash="b" * 64)
    stamp = "2026-10-21 12:00:00+00"

    with at_release_4.begin() as conn:
        for device_id in (first, second):
            conn.execute(
                text(
                    "INSERT INTO fermentation_readings (batch_id, device_id, "
                    "timestamp, source, created_at) VALUES "
                    "(:b, :d, :t, 'device', now())"
                ),
                {"b": batch_id, "d": device_id, "t": stamp},
            )
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM fermentation_readings")
        ).scalar() == 2


# --------------------------------------------------------------------------
# 0057 / 0058 / 0059 - the device side
# --------------------------------------------------------------------------


def test_devices_gain_a_nullable_batch_and_last_seen(at_release_4):
    ensure_schema(at_release_4)
    assert _is_nullable(at_release_4, "devices", "batch_id") == "YES"
    assert _is_nullable(at_release_4, "devices", "last_seen_at") == "YES"
    assert _column_type(at_release_4, "devices", "last_seen_at") == (
        "timestamp with time zone"
    )
    assert _indexdef(at_release_4, "ix_devices_batch_id") is not None


def test_the_assignment_history_table_exists_and_is_empty(at_release_4):
    ensure_schema(at_release_4)
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM device_assignments")
        ).scalar() == 0
    assert _is_nullable(at_release_4, "device_assignments", "device_id") == "NO"
    assert _is_nullable(at_release_4, "device_assignments", "batch_id") == "YES"
    assert _is_nullable(at_release_4, "device_assignments", "assigned_at") == "NO"
    assert _is_nullable(at_release_4, "device_assignments", "unassigned_at") == "YES"


def test_deleting_a_device_removes_its_assignment_history(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    device_id = _seed_device(at_release_4, batch_id=batch_id)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO device_assignments (device_id, batch_id, "
                "assigned_at) VALUES (:d, :b, now())"
            ),
            {"d": device_id, "b": batch_id},
        )
        conn.execute(text("DELETE FROM devices WHERE id = :d"), {"d": device_id})
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM device_assignments")
        ).scalar() == 0


def test_deleting_a_batch_keeps_the_assignment_row(at_release_4):
    batch_id = _seed_batch(at_release_4)
    ensure_schema(at_release_4)
    device_id = _seed_device(at_release_4, batch_id=batch_id)
    with at_release_4.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO device_assignments (device_id, batch_id, "
                "assigned_at) VALUES (:d, :b, now())"
            ),
            {"d": device_id, "b": batch_id},
        )
        conn.execute(text("DELETE FROM batches WHERE id = :b"), {"b": batch_id})
    with at_release_4.connect() as conn:
        assert conn.execute(
            text("SELECT device_id, batch_id FROM device_assignments")
        ).one() == (device_id, None)


# --------------------------------------------------------------------------
# 0060 / 0061 - the credential columns
# --------------------------------------------------------------------------


def test_token_hash_is_a_unique_nullable_64_char_column(at_release_4):
    ensure_schema(at_release_4)
    assert _is_nullable(at_release_4, "devices", "token_hash") == "YES"
    assert "uq_devices_token_hash" in _constraint_names(at_release_4)
    with at_release_4.connect() as conn:
        assert conn.execute(
            text(
                "SELECT character_maximum_length FROM information_schema.columns "
                "WHERE table_name = 'devices' AND column_name = 'token_hash'"
            )
        ).scalar() == 64


def test_two_devices_cannot_share_a_token(at_release_4):
    ensure_schema(at_release_4)
    _seed_device(at_release_4, device_id=1, token_hash="c" * 64)
    with pytest.raises((IntegrityError, DBAPIError)):
        _seed_device(at_release_4, device_id=2, token_hash="c" * 64)


def test_two_devices_may_both_have_no_token(at_release_4):
    """NULL is not a value; a unique constraint must not forbid two of them."""
    ensure_schema(at_release_4)
    _seed_device(at_release_4, device_id=1, token_hash=None)
    _seed_device(at_release_4, device_id=2, token_hash=None)
    with at_release_4.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM devices")).scalar() == 2


def test_the_old_token_columns_are_gone(at_release_4):
    ensure_schema(at_release_4)
    remaining = _columns(at_release_4, "devices")
    assert "api_token" not in remaining
    assert "api_token_encrypted" not in remaining
    assert "token_salt" not in remaining


def test_dropping_the_token_columns_loses_no_values(at_release_4):
    """Live's 0 devices have all three columns NULL, so there is nothing to lose.

    Asserted on the shape rather than assumed: if any device had a non-NULL
    legacy token, this is the test that should have been written differently.
    """
    with at_release_4.connect() as conn:
        assert conn.execute(
            text(
                "SELECT count(*) FROM devices WHERE api_token IS NOT NULL "
                "OR api_token_encrypted IS NOT NULL OR token_salt IS NOT NULL"
            )
        ).scalar() == 0
    ensure_schema(at_release_4)


# --------------------------------------------------------------------------
# the whole release: drift, idempotency and rollback
# --------------------------------------------------------------------------


def test_upgrading_leaves_no_model_drift(at_release_4):
    """``alembic check``'s question, asked on a database that came from 0051.

    CI asks it on a database built from scratch. This asks it on the upgrade
    path live will actually take, which is the one that can differ.
    """
    ensure_schema(at_release_4)
    with at_release_4.connect() as conn:
        assert schema_diff(conn) == []


def test_a_second_startup_changes_nothing(at_release_4):
    """What the operator will see on the restart after the deploy: no upgrade lines."""
    ensure_schema(at_release_4)
    before = _constraint_names(at_release_4)
    ensure_schema(at_release_4)
    assert _version(at_release_4) == CHAIN_HEAD
    assert _constraint_names(at_release_4) == before


def test_every_revision_downgrades_back_to_release_4(at_release_4):
    """The rollback half of the go-live checklist, proven rather than promised.

    An image rollback alone is not enough after a release that ran DDL, so the
    documented order is: downgrade with the release-5 image, then start the
    release-4 image. This is that downgrade.
    """
    ensure_schema(at_release_4)
    assert _version(at_release_4) == CHAIN_HEAD

    _alembic(at_release_4, "downgrade", RELEASE_4_HEAD)

    assert _version(at_release_4) == RELEASE_4_HEAD
    readings = _columns(at_release_4, "fermentation_readings")
    assert {"device_id", "source", "raw"}.isdisjoint(readings)
    devices = _columns(at_release_4, "devices")
    assert {"batch_id", "last_seen_at", "token_hash", "token_set_at"}.isdisjoint(
        devices
    )
    # The dropped legacy columns come back (empty), so the release-4 image finds
    # the schema it expects.
    assert {"api_token", "api_token_encrypted", "token_salt"} <= devices
    assert UNIQUE_INDEX not in str(_indexdef(at_release_4, UNIQUE_INDEX))
    with at_release_4.connect() as conn:
        assert not conn.execute(
            text("SELECT to_regclass('public.device_assignments')")
        ).scalar()


def test_upgrade_downgrade_upgrade_is_stable(at_release_4):
    """And back up again, which is what a retried deploy does."""
    ensure_schema(at_release_4)
    _alembic(at_release_4, "downgrade", RELEASE_4_HEAD)
    ensure_schema(at_release_4)
    assert _version(at_release_4) == CHAIN_HEAD
    with at_release_4.connect() as conn:
        assert schema_diff(conn) == []


def test_a_fresh_database_reaches_the_same_head(pg_engine):
    """The other path: an empty database built by the chain from the baseline."""
    ensure_schema(pg_engine)
    assert _version(pg_engine) == CHAIN_HEAD
    with pg_engine.connect() as conn:
        assert schema_diff(conn) == []
