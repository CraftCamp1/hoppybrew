"""What ``0081_recipe_audit_cols`` does to a PostgreSQL schema and to the rows in it (#318, #446).

``0081`` adds ``recipes.created_at`` / ``updated_at`` and drops the dead
``beer_styles.created_by``. It runs on deploy against real recipes, and the
part a review cannot see by reading it is what it leaves in the rows that were
already there:

- an existing recipe is **not** stamped with the time of the deploy --
  ``ADD COLUMN ... DEFAULT now()`` would do exactly that, which is why the
  default is set afterwards and why this is tested on a real server;
- a recipe the importer wrote ``water`` rows for is dated from them, to the
  instant they were written, whatever ``TimeZone`` the server renders in;
- a recipe with no such row keeps ``created_at`` NULL, and ``updated_at`` is
  NULL on every existing row;
- a recipe inserted afterwards gets both from the database;
- nothing else in ``recipes`` or ``beer_styles`` changes;
- a second run, and a run over a half-applied database, are harmless;
- the downgrade removes the two columns and puts ``created_by`` back.

SQLite cannot show the first two: it has no ``timestamptz`` and no session
time zone.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #318/#446 "
    "recipe audit column migration tests",
)

AUDIT = "0081_recipe_audit_cols"
PREVIOUS_HEAD = "0080_money_numeric"
CHAIN_HEAD = chain_head()

AWARE = "timestamp with time zone"

# The import the seeded recipes are dated to: a naive value, as ``water``
# holds it, and the instant it means on a server whose TimeZone is UTC.
IMPORTED_NAIVE = "2026-04-21 19:38:23.658817"
IMPORTED_AT = datetime(2026, 4, 21, 19, 38, 23, 658817, tzinfo=timezone.utc)


def _new_database(timezone_name=None):
    """Create an empty database; return ``(engine, drop)``."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_audit_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
        if timezone_name:
            # Every later connection to this database renders in this zone.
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
    """An engine onto a brand-new empty database, dropped afterwards."""
    engine, drop = _new_database()
    try:
        yield engine
    finally:
        drop()


@pytest.fixture
def cet_engine():
    """The same, on a database whose sessions run in ``Europe/Berlin``."""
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


def _column(engine, table, column):
    """``(data_type, is_nullable, column_default)`` or ``None`` if absent."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT data_type, is_nullable, column_default "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()
    return tuple(row) if row else None


def _audit(engine):
    """``{recipe name: (created_at, updated_at)}``."""
    with engine.connect() as conn:
        return {
            name: (created_at, updated_at)
            for name, created_at, updated_at in conn.execute(
                text("SELECT name, created_at, updated_at FROM recipes")
            )
        }


def _recipe(conn, name, is_batch=False):
    return conn.execute(
        text(
            "INSERT INTO recipes (name, is_batch, batch_size, notes) "
            "VALUES (:name, :is_batch, 20.5, 'as written') RETURNING id"
        ),
        {"name": name, "is_batch": is_batch},
    ).scalar()


def _water(conn, recipe_id, created_at=None, name="Target water"):
    """A water row as the importer writes it; ``created_at`` naive or DEFAULT."""
    conn.execute(
        text(
            "INSERT INTO water (name, profile_type, calcium, magnesium, sodium, "
            "chloride, sulfate, bicarbonate, is_default, is_custom, recipe_id, "
            "created_at) VALUES (:name, 'target', 0, 0, 0, 0, 0, 0, false, true, "
            ":recipe_id, COALESCE(CAST(:created_at AS timestamp), now()))"
        ),
        {"name": name, "recipe_id": recipe_id, "created_at": created_at},
    )


def _recipes_checksum(engine):
    """Every column ``recipes`` had before ``0081``, every row, in id order."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(r) - 'created_at' - "
                "'updated_at')::text), '' ORDER BY id)), count(*) FROM recipes r"
            )
        ).one()


def _styles_checksum(engine):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(b) - 'created_by')::text), "
                "'' ORDER BY id)), count(*) FROM beer_styles b"
            )
        ).one()


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, with recipes that can and cannot be dated."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        imported = _recipe(conn, "Imported")
        _water(conn, imported, IMPORTED_NAIVE, "Source water")
        _water(conn, imported, IMPORTED_NAIVE, "Target water")

        snapshot = _recipe(conn, "Imported batch copy", is_batch=True)
        _water(conn, snapshot, IMPORTED_NAIVE)

        # Two rows written at different times: the earlier one is the import.
        twice = _recipe(conn, "Two water rows")
        _water(conn, twice, "2026-06-01 10:00:00", "Later")
        _water(conn, twice, "2026-05-01 09:30:00", "Earlier")

        _recipe(conn, "Typed in by hand")
        _recipe(conn, "Batch copy made in the app", is_batch=True)

        # A library profile belongs to no recipe and dates nothing.
        _water(conn, None, "2026-01-01 00:00:00", "Library profile")

        conn.execute(
            text(
                "INSERT INTO beer_styles (name, style_code, ibu_min) VALUES "
                "('American IPA', '21A', 40), ('Czech Premium Pale Lager', '3B', 30)"
            )
        )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0081`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == AUDIT`` while ``0081`` was the head.
    ``0082_brew_day_volumes`` (#457) went on top, and the tripwire now lives
    in ``test_brew_day_volumes_postgres``. What is still worth holding here is
    that ``0081`` follows ``0080`` directly, with nothing wedged in.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, AUDIT]
    assert revisions.index(AUDIT) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_upgrade_adds_two_aware_nullable_columns_and_the_downgrade_removes_them(
    pg_engine,
):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "recipes", "created_at") is None
    assert _column(pg_engine, "recipes", "updated_at") is None

    _alembic(pg_engine, "upgrade", AUDIT)
    assert _column(pg_engine, "recipes", "created_at") == (AWARE, "YES", "now()")
    assert _column(pg_engine, "recipes", "updated_at") == (AWARE, "YES", "now()")
    assert _version(pg_engine) == AUDIT

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "recipes", "created_at") is None
    assert _column(pg_engine, "recipes", "updated_at") is None
    assert _version(pg_engine) == PREVIOUS_HEAD

    _alembic(pg_engine, "upgrade", AUDIT)
    assert _column(pg_engine, "recipes", "created_at") == (AWARE, "YES", "now()")


def test_the_dead_beer_style_column_goes_and_the_downgrade_puts_it_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "beer_styles", "created_by") == ("integer", "YES", None)

    _alembic(pg_engine, "upgrade", AUDIT)
    assert _column(pg_engine, "beer_styles", "created_by") is None

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "beer_styles", "created_by") == ("integer", "YES", None)


# --------------------------------------------------------------------------
# the rows that were already there
# --------------------------------------------------------------------------


def test_no_existing_recipe_is_stamped_with_the_time_of_the_upgrade(seeded):
    """The failure this migration is shaped around.

    ``ADD COLUMN created_at timestamptz DEFAULT now()`` fills every existing
    row with the moment it ran. Nothing here may be dated to today.
    """
    with seeded.connect() as conn:
        before = conn.execute(text("SELECT now()")).scalar()

    _alembic(seeded, "upgrade", AUDIT)

    audit = _audit(seeded)
    assert len(audit) == 5
    for name, (created_at, updated_at) in audit.items():
        assert updated_at is None, name
        assert created_at is None or created_at < before - timedelta(days=1), name


def test_a_recipe_is_dated_from_the_water_rows_the_importer_wrote_with_it(seeded):
    _alembic(seeded, "upgrade", AUDIT)

    audit = _audit(seeded)
    assert audit["Imported"] == (IMPORTED_AT, None)
    assert audit["Imported batch copy"] == (IMPORTED_AT, None)
    # The earliest of its rows.
    assert audit["Two water rows"] == (
        datetime(2026, 5, 1, 9, 30, tzinfo=timezone.utc),
        None,
    )


def test_a_recipe_that_cannot_be_dated_stays_null(seeded):
    """No water row, so no date -- not today's, and not a neighbour's."""
    _alembic(seeded, "upgrade", AUDIT)

    audit = _audit(seeded)
    assert audit["Typed in by hand"] == (None, None)
    assert audit["Batch copy made in the app"] == (None, None)


def test_a_batch_does_not_date_its_recipe_copy(seeded):
    """``batches.created_at`` is naive and can be typed; it is not a source."""
    with seeded.begin() as conn:
        recipe_id = conn.execute(
            text("SELECT id FROM recipes WHERE name = 'Batch copy made in the app'")
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                "batch_size, status, brewer, brew_date, created_at, updated_at) "
                "VALUES (:r, 'Batch', 1, 20, 'planning', 'Brewer', "
                "'2026-12-05 12:00:00', '2026-12-05 12:00:00', '2026-12-07 19:48:41')"
            ),
            {"r": recipe_id},
        )

    _alembic(seeded, "upgrade", AUDIT)

    assert _audit(seeded)["Batch copy made in the app"] == (None, None)


def test_nothing_else_in_recipes_or_beer_styles_changes(seeded):
    recipes_before = _recipes_checksum(seeded)
    styles_before = _styles_checksum(seeded)
    assert recipes_before[1] == 5 and styles_before[1] == 2

    _alembic(seeded, "upgrade", AUDIT)
    assert _recipes_checksum(seeded) == recipes_before
    assert _styles_checksum(seeded) == styles_before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _recipes_checksum(seeded) == recipes_before
    assert _styles_checksum(seeded) == styles_before

    _alembic(seeded, "upgrade", AUDIT)
    assert _recipes_checksum(seeded) == recipes_before
    assert _styles_checksum(seeded) == styles_before


def test_the_water_rows_are_read_and_not_written(seeded):
    def water(engine):
        with engine.connect() as conn:
            return conn.execute(
                text(
                    "SELECT md5(string_agg(md5(to_jsonb(w)::text), '' ORDER BY id)) "
                    "FROM water w"
                )
            ).scalar()

    before = water(seeded)
    _alembic(seeded, "upgrade", AUDIT)
    assert water(seeded) == before


# --------------------------------------------------------------------------
# the zone the naive source value is read in
# --------------------------------------------------------------------------


def test_the_instant_survives_on_a_server_that_does_not_run_in_utc(cet_engine):
    """``water.created_at`` is ``now()`` rendered in the server's TimeZone.

    Here that is Europe/Berlin, so the stored wall clock is one or two
    hours ahead of UTC. Read as UTC it would date the recipe an hour or two
    late; read through the server's own setting it comes back as the instant
    the row was written, which is recorded beside it for comparison.
    """
    engine = cet_engine
    _alembic(engine, "upgrade", PREVIOUS_HEAD)
    with engine.begin() as conn:
        assert conn.execute(text("SHOW timezone")).scalar() == "Europe/Berlin"
        recipe_id = _recipe(conn, "Imported off UTC")
        _water(conn, recipe_id)  # DEFAULT now(), as the importer leaves it
        written_at = conn.execute(text("SELECT now()")).scalar()
        naive = conn.execute(text("SELECT created_at FROM water")).scalar()
    # The seed really is a local wall clock, not UTC.
    assert naive != written_at.astimezone(timezone.utc).replace(tzinfo=None)

    _alembic(engine, "upgrade", AUDIT)

    assert _audit(engine)["Imported off UTC"] == (written_at, None)


# --------------------------------------------------------------------------
# rows written afterwards
# --------------------------------------------------------------------------


def test_a_recipe_inserted_after_the_upgrade_is_stamped_by_the_database(seeded):
    _alembic(seeded, "upgrade", AUDIT)

    with seeded.begin() as conn:
        _recipe(conn, "Written after the upgrade")
        now = conn.execute(text("SELECT now()")).scalar()

    created_at, updated_at = _audit(seeded)["Written after the upgrade"]
    assert created_at == now
    assert updated_at == now
    assert created_at.tzinfo is not None


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless_and_overwrites_nothing(seeded):
    _alembic(seeded, "upgrade", AUDIT)
    with seeded.begin() as conn:
        # What the application does between two runs: a new recipe, an edit.
        _recipe(conn, "Written between the runs")
        conn.execute(
            text(
                "UPDATE recipes SET updated_at = '2026-12-01 08:00:00+00' "
                "WHERE name = 'Typed in by hand'"
            )
        )
    before = _audit(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )

    _alembic(seeded, "upgrade", AUDIT)

    assert _audit(seeded) == before
    assert before["Typed in by hand"][0] is None
    assert _column(seeded, "beer_styles", "created_by") is None
    assert _version(seeded) == AUDIT


def test_a_half_applied_database_is_finished(seeded):
    """One column added by hand, as after an interrupted manual attempt."""
    with seeded.begin() as conn:
        conn.execute(text("ALTER TABLE recipes ADD COLUMN created_at timestamptz"))
        conn.execute(text("ALTER TABLE beer_styles DROP COLUMN created_by"))

    _alembic(seeded, "upgrade", AUDIT)

    assert _column(seeded, "recipes", "created_at") == (AWARE, "YES", "now()")
    assert _column(seeded, "recipes", "updated_at") == (AWARE, "YES", "now()")
    assert _audit(seeded)["Imported"] == (IMPORTED_AT, None)
    assert _audit(seeded)["Typed in by hand"] == (None, None)


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", AUDIT)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": AUDIT})

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _column(seeded, "recipes", "created_at") is None
    assert _column(seeded, "recipes", "updated_at") is None
    assert _column(seeded, "beer_styles", "created_by") == ("integer", "YES", None)


def test_a_second_upgrade_dates_the_same_rows_to_the_same_instant(seeded):
    _alembic(seeded, "upgrade", AUDIT)
    first = _audit(seeded)

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    _alembic(seeded, "upgrade", AUDIT)

    assert _audit(seeded) == first


# --------------------------------------------------------------------------
# beer_styles.created_by
# --------------------------------------------------------------------------


def test_the_restored_column_is_empty_and_the_styles_are_untouched(seeded):
    _alembic(seeded, "upgrade", AUDIT)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    with seeded.connect() as conn:
        rows = conn.execute(
            text("SELECT name, style_code, ibu_min, created_by FROM beer_styles ORDER BY id")
        ).all()
    assert [tuple(row) for row in rows] == [
        ("American IPA", "21A", 40, None),
        ("Czech Premium Pale Lager", "3B", 30, None),
    ]


def test_a_value_somebody_typed_into_the_dead_column_does_not_stop_the_upgrade(
    seeded, caplog
):
    """No version of the app wrote one; hand-written SQL could have.

    The column still goes -- nothing can read it -- and the count is logged.
    """
    with seeded.begin() as conn:
        conn.execute(text("UPDATE beer_styles SET created_by = 7 WHERE style_code = '21A'"))

    with caplog.at_level("WARNING", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", AUDIT)

    assert _column(seeded, "beer_styles", "created_by") is None
    assert "beer_styles.created_by held 1 value(s)" in caplog.text
