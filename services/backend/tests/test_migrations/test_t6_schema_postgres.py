"""What the Brewfather forward's migrations do to a PostgreSQL schema, and to live's rows.

Three things in this release can only be answered by a real server:

- the two new revisions (``0062``, ``0063``) and their rollback, from the exact
  revision live is at (``0061``);
- the FK ``ON DELETE SET NULL`` that makes the device assignment fix necessary
  in the first place -- SQLite does not enforce FK actions, so the endpoint test
  in ``tests/test_endpoints/test_batches.py`` cannot see it;
- the ``0052`` idempotency guard, which is about what ``AT TIME ZONE`` does to a
  column that is already ``timestamptz``, under a session whose ``TimeZone`` is
  not UTC. There is no SQLite equivalent of any part of that sentence.

They skip without a server and run in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t6_schema_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modules.schema_manager import ensure_schema, schema_diff

from .chain import chain_head

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "Brewfather forward schema tests",
)

# This release's head, by name.
#
# It was also the end of the chain when this file was written, and the tripwire
# below asserted that -- "so a revision added without updating this file is
# noticed here rather than nowhere". It did its job: packaging added ``0064`` and
# ``0065`` and this file is where that first showed up. The "end of the chain"
# claim has moved to the release that now holds it,
# ``test_t7b1_packaging_postgres.py``, and what stays here is the fact that is
# still release 6's to assert: ``0063`` is in the chain, and everything this
# file proves happens on the way to the head rather than at it.
RELEASE_6_HEAD = "0063_devices_forward_state"
CHAIN_HEAD = chain_head()
# What release 5 recorded, and what live runs right now: the rollback target,
# and where every downgrade below has to land.
RELEASE_5_HEAD = "0061_drop_device_tokens"

NEW_COLUMNS = {
    "brewfather_url",
    "last_forwarded_at",
    "last_forward_status",
    "last_forward_detail",
}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t6_%s" % uuid.uuid4().hex[:10]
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
def at_release_5(pg_engine):
    """A database built to release 5's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_5_HEAD)
    assert _version(pg_engine) == RELEASE_5_HEAD
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``.

    The connection is injected through ``config.attributes`` exactly as
    ``modules.schema_manager`` does, because the root ``conftest.py`` forces
    ``DATABASE_URL`` to SQLite before anything imports.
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


def _column(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type, is_nullable, character_maximum_length "
                "FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()


def _seed_batch(engine, batch_id=1):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T6 recipe')"))
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, recipe_id) VALUES "
                "(:id, 'T6 batch', :id, 20, 'fermenting', 'Tester', "
                "'2026-10-21 12:00:00', 1)"
            ),
            {"id": batch_id},
        )
    return batch_id


def _seed_device(engine, device_id=1, batch_id=None):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO devices (id, name, device_type, batch_id, "
                "token_hash) VALUES (:id, 'T6 iSpindel', 'ispindel', :b, :h)"
            ),
            {"id": device_id, "b": batch_id, "h": "b" * 64},
        )
    return device_id


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_this_release_is_in_the_chain(at_release_5):
    """``0063`` is still reachable, and still reached before the head.

    This used to assert ``CHAIN_HEAD == RELEASE_6_HEAD``, i.e. that release 6
    was the end of the chain. Release 8 added ``0064`` and ``0065``, so that is
    no longer true and asserting it would only be a reminder to edit this file
    again. The claim that outlives release 6 is this one: the revision exists,
    it is an ancestor of whatever the head now is, and a later release cannot
    quietly drop it -- which is what would make the rest of this file prove
    nothing.
    """
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from pathlib import Path

    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    script = ScriptDirectory.from_config(config)

    ancestry = {r.revision for r in script.iterate_revisions(CHAIN_HEAD, "base")}
    assert RELEASE_6_HEAD in ancestry
    # And it is reached on the way to the head, which `at_release_5` upgrading
    # to RELEASE_6_HEAD in every test below depends on.
    assert script.get_revision(RELEASE_6_HEAD) is not None


def test_release_5_has_none_of_this(at_release_5):
    """Live's shape today: a device with nowhere to forward to."""
    assert NEW_COLUMNS.isdisjoint(_columns(at_release_5, "devices"))


def test_live_has_no_devices_to_migrate(at_release_5):
    """The measurement this release's migrations were sized against.

    0 devices on the 2026-10-21 05:33 dump, so both revisions are
    ``ADD COLUMN ... NULL`` against an empty table. Asserted here as the
    *shape* of the claim -- a release-5 database has no device rows of its own
    -- so that a future release which starts seeding devices makes somebody
    re-read the migration notes.
    """
    with at_release_5.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM devices")).scalar() == 0


# --------------------------------------------------------------------------
# 0062 and 0063 - the new columns
# --------------------------------------------------------------------------


def test_the_forwarding_columns_are_added_nullable(at_release_5):
    ensure_schema(at_release_5)
    assert _version(at_release_5) == CHAIN_HEAD
    assert NEW_COLUMNS <= _columns(at_release_5, "devices")

    # Nullable is the whole design: NULL means "no forwarding", which is every
    # existing device and every new one until a URL is typed in.
    for column in NEW_COLUMNS:
        assert _column(at_release_5, "devices", column)[1] == "YES", column


def test_the_url_column_is_unbounded_text(at_release_5):
    """A third party's URL length is not ours to cap."""
    ensure_schema(at_release_5)
    data_type, _nullable, max_length = _column(
        at_release_5, "devices", "brewfather_url"
    )
    assert data_type == "text"
    assert max_length is None


def test_the_forward_clock_is_timestamptz(at_release_5):
    """Same rule as every other clock column since 0052."""
    ensure_schema(at_release_5)
    assert _column(at_release_5, "devices", "last_forwarded_at")[0] == (
        "timestamp with time zone"
    )


def test_the_status_columns_are_bounded(at_release_5):
    ensure_schema(at_release_5)
    assert _column(at_release_5, "devices", "last_forward_status")[2] == 16
    assert _column(at_release_5, "devices", "last_forward_detail")[2] == 200


def test_an_existing_device_keeps_its_values_and_forwards_nowhere(at_release_5):
    """The upgrade live would take if the brewer creates an iSpindel first."""
    batch_id = _seed_batch(at_release_5)
    _seed_device(at_release_5, batch_id=batch_id)

    ensure_schema(at_release_5)

    with at_release_5.connect() as conn:
        row = conn.execute(
            text(
                "SELECT name, device_type, batch_id, token_hash, "
                "brewfather_url, last_forwarded_at, last_forward_status "
                "FROM devices WHERE id = 1"
            )
        ).one()
    assert row[0] == "T6 iSpindel"
    assert row[1] == "ispindel"
    assert row[2] == batch_id
    assert row[3] == "b" * 64
    # Off, for a device that existed before the feature did.
    assert row[4] is None
    assert row[5] is None
    assert row[6] is None


def test_re_running_the_new_revisions_is_a_no_op(at_release_5):
    """The guards: each revision checks for its own columns before adding them."""
    ensure_schema(at_release_5)
    before = _columns(at_release_5, "devices")

    # Re-run both upgrade bodies directly against a database that already has
    # them, which is what a hand-stamped or half-applied database would do.
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    with at_release_5.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(backend / "migrations"))
        config.attributes["connection"] = connection
        command.stamp(config, RELEASE_5_HEAD)
    ensure_schema(at_release_5)

    assert _columns(at_release_5, "devices") == before
    assert _version(at_release_5) == CHAIN_HEAD


# --------------------------------------------------------------------------
# 0052's idempotency guard (a review follow-up)
# --------------------------------------------------------------------------


def _run_0052_upgrade(engine, session_time_zone):
    """Run 0052's upgrade body once, under a given session ``TimeZone``.

    Not through Alembic: the point is what the SQL does when the column is
    already ``timestamptz``, which Alembic will never ask for again on a
    database that has passed 0052. A broken guard here would be invisible to
    every other test in the suite and catastrophic on a re-run.
    """
    import importlib.util
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[2]
        / "migrations"
        / "versions"
        / "0052_readings_timestamptz.py"
    )
    spec = importlib.util.spec_from_file_location("rev_0052", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    with engine.begin() as conn:
        # SET takes no bind parameters; the zone names are this module's own
        # constants.
        conn.execute(text(f"SET TIME ZONE '{session_time_zone}'"))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            module.upgrade()


def test_0052_run_twice_under_a_non_utc_session_does_not_move_a_reading(
    at_release_5,
):
    """The bug the guard prevents, measured.

    ``AT TIME ZONE 'UTC'`` means two different things depending on what it is
    applied to. On a naive column it attaches UTC -- what 0052 wants. On a
    column that is already ``timestamptz`` it *strips* the zone, and the
    surrounding cast then re-reads the result through the session's
    ``TimeZone``. Unguarded, a second run under ``Europe/Oslo`` moves every
    reading two hours.
    """
    ensure_schema(at_release_5)
    batch_id = _seed_batch(at_release_5)
    stamped = datetime(2026, 10, 21, 10, 30, 0, tzinfo=timezone.utc)
    with at_release_5.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (batch_id, timestamp, "
                "created_at, gravity, source) VALUES (:b, :t, :t, 1.048, "
                "'manual')"
            ),
            {"b": batch_id, "t": stamped},
        )

    def _stored():
        with at_release_5.connect() as conn:
            conn.execute(text("SET TIME ZONE 'UTC'"))
            return conn.execute(
                text("SELECT timestamp, created_at FROM fermentation_readings")
            ).one()

    before = _stored()
    assert before[0] == stamped

    _run_0052_upgrade(at_release_5, "Europe/Oslo")
    assert _stored() == before, "a re-run must not move an instant"

    _run_0052_upgrade(at_release_5, "America/Los_Angeles")
    assert _stored() == before, "nor must a third, from another zone"


def test_0052_still_converts_a_naive_column(at_release_5):
    """The guard must not have turned the migration into a no-op.

    Run against a database at release 4's shape -- where the columns really are
    naive -- the conversion still happens and still reads the value as UTC.
    """
    _alembic(at_release_5, "downgrade", "0051_drop_user_password")
    batch_id = _seed_batch(at_release_5)
    with at_release_5.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (batch_id, timestamp, "
                "created_at, gravity) VALUES (:b, '2026-10-21 10:30:00', "
                "'2026-10-21 10:30:00', 1.048)"
            ),
            {"b": batch_id},
        )

    _run_0052_upgrade(at_release_5, "Europe/Oslo")

    with at_release_5.connect() as conn:
        conn.execute(text("SET TIME ZONE 'UTC'"))
        stored = conn.execute(
            text("SELECT timestamp FROM fermentation_readings")
        ).scalar()
    assert stored == datetime(2026, 10, 21, 10, 30, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# the FK the device assignment fix exists for
# --------------------------------------------------------------------------


def test_deleting_a_batch_empties_the_assignment_batch_id(at_release_5):
    """Why the closing note carries the batch id.

    ``device_assignments.batch_id`` is ON DELETE SET NULL, so the id is gone
    from the column the moment the batch goes. The endpoint closes the row and
    writes the id into the note *before* the delete, because this is the last
    moment both facts exist. SQLite does not enforce FK actions, so this is the
    only place the loss is visible.
    """
    ensure_schema(at_release_5)
    batch_id = _seed_batch(at_release_5)
    device_id = _seed_device(at_release_5, batch_id=batch_id)
    with at_release_5.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO device_assignments (device_id, batch_id, "
                "assigned_at, note) VALUES (:d, :b, now(), 'device created')"
            ),
            {"d": device_id, "b": batch_id},
        )
        # What the endpoint does, in the same transaction order.
        conn.execute(
            text(
                "UPDATE device_assignments SET unassigned_at = now(), "
                "note = note || '; batch ' || :b || ' deleted' "
                "WHERE batch_id = :b AND unassigned_at IS NULL"
            ),
            {"b": batch_id},
        )
        conn.execute(text("DELETE FROM batches WHERE id = :b"), {"b": batch_id})

    with at_release_5.connect() as conn:
        row = conn.execute(
            text(
                "SELECT batch_id, unassigned_at, note FROM device_assignments "
                "WHERE device_id = :d"
            ),
            {"d": device_id},
        ).one()
        # The device is unassigned by its own SET NULL, and still exists.
        assert conn.execute(
            text("SELECT batch_id FROM devices WHERE id = :d"), {"d": device_id}
        ).scalar() is None

    assert row[0] is None, "the column is emptied by the FK"
    assert row[1] is not None, "but the row is closed"
    assert row[2] == f"device created; batch {batch_id} deleted"


# --------------------------------------------------------------------------
# the whole release: drift, idempotency and rollback
# --------------------------------------------------------------------------


def test_upgrading_leaves_no_model_drift(at_release_5):
    """``alembic check``'s question, on the upgrade path live will take."""
    ensure_schema(at_release_5)
    with at_release_5.connect() as conn:
        assert schema_diff(conn) == []


def test_a_second_startup_changes_nothing(at_release_5):
    """What the operator sees on the restart after the deploy: no upgrade lines."""
    ensure_schema(at_release_5)
    before = _columns(at_release_5, "devices")
    ensure_schema(at_release_5)
    assert _version(at_release_5) == CHAIN_HEAD
    assert _columns(at_release_5, "devices") == before


def test_every_revision_downgrades_back_to_release_5(at_release_5):
    """The rollback half of the go-live checklist, proven rather than promised.

    An image rollback alone is not enough after a release that ran DDL, so the
    documented order is: downgrade with the release-6 image, then start the
    release-5 image. This is that downgrade.
    """
    ensure_schema(at_release_5)
    assert _version(at_release_5) == CHAIN_HEAD

    _alembic(at_release_5, "downgrade", RELEASE_5_HEAD)

    assert _version(at_release_5) == RELEASE_5_HEAD
    assert NEW_COLUMNS.isdisjoint(_columns(at_release_5, "devices"))
    # Everything release 5 owns is still there, so its image finds the schema
    # it expects.
    assert {"token_hash", "token_set_at", "batch_id", "last_seen_at"} <= _columns(
        at_release_5, "devices"
    )


def test_a_device_survives_the_downgrade(at_release_5):
    """Rolling back loses the forwarding setting, and nothing else."""
    ensure_schema(at_release_5)
    batch_id = _seed_batch(at_release_5)
    _seed_device(at_release_5, batch_id=batch_id)
    with at_release_5.begin() as conn:
        conn.execute(
            text(
                "UPDATE devices SET brewfather_url = "
                "'http://log.brewfather.net/ispindel?id=rollbackTest' "
                "WHERE id = 1"
            )
        )

    _alembic(at_release_5, "downgrade", RELEASE_5_HEAD)

    with at_release_5.connect() as conn:
        row = conn.execute(
            text("SELECT name, batch_id, token_hash FROM devices WHERE id = 1")
        ).one()
    assert row == ("T6 iSpindel", batch_id, "b" * 64)


def test_upgrade_downgrade_upgrade_is_stable(at_release_5):
    """And back up again, which is what a retried deploy does."""
    ensure_schema(at_release_5)
    _alembic(at_release_5, "downgrade", RELEASE_5_HEAD)
    ensure_schema(at_release_5)
    assert _version(at_release_5) == CHAIN_HEAD
    with at_release_5.connect() as conn:
        assert schema_diff(conn) == []


def test_a_fresh_database_reaches_the_same_head(pg_engine):
    """The other path: an empty database built by the chain from the baseline."""
    ensure_schema(pg_engine)
    assert _version(pg_engine) == CHAIN_HEAD
    with pg_engine.connect() as conn:
        assert schema_diff(conn) == []
