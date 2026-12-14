"""What ``0077``-``0079`` do to a PostgreSQL schema, and to live's rows (#451).

``0077_equipment_pot_cols`` adds ``equipment.max_volume`` and
``recipes.equipment_id``; ``0078_equipment_merge`` collapses live's 40
``equipment`` rows onto the 5 pots behind them and repoints every recipe and
batch; ``0079_equipment_drop_plan`` removes the four columns that made a pot
look like a plan.

What is worth proving is not the DDL but the merge: that the right rows
survive, that **no batch loses the kettle it was planned on**, and that a group
whose hardware disagrees stops the migration instead of being guessed at.

The fixture below is live's shape in miniature, taken from the 2026-10-25 dump:
thirteen "Brewster Beacon 70L" rows differing only in the numbers that belong
to the recipe, two "Brewster beacon 40" differing in capitalisation and
efficiency, and one "Grainfather" whose name states no capacity.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place these
revisions execute at all is a real server.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_equipment_merge_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #451 "
    "equipment merge migration tests",
)

POT_COLS = "0077_equipment_pot_cols"
MERGE = "0078_equipment_merge"
DROP_PLAN = "0079_equipment_drop_plan"
# What live ran before this release: the rollback target. (Written against
# ``0072`` in October; main gained ``0073``-``0076`` before this merged.)
PREVIOUS_HEAD = "0076_batch_annotations"
CHAIN_HEAD = chain_head()

DROPPED_COLUMNS = {
    "batch_size",
    "boil_size",
    "boil_time",
    "display_batch_size",
    "display_boil_size",
    "recipe_id",
}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_451_%s" % uuid.uuid4().hex[:10]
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
def before_this_release(pg_engine):
    """A database at live's pre-#451 head, with live's duplicate shape in it."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _version(pg_engine) == PREVIOUS_HEAD
    _seed_live_shape(pg_engine)
    return pg_engine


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


def _rows(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).mappings().all()


# --------------------------------------------------------------------------
# live's shape, in miniature
# --------------------------------------------------------------------------

# (equipment name, recipe batch size, brewhouse efficiency). Every row in a
# group describes one pot; what differs is what belongs to the recipe.
LIVE_SHAPE = [
    ("Brewster Beacon 70L", 50.0, 77.7),
    ("Brewster Beacon 70L (2)", 25.0, 74.7),
    ("Brewster Beacon 70L (3)", 50.0, 75.0),
    ("Brewster beacon 40", 25.0, 74.6),
    ("Brewster beacon 40 (2)", 25.0, 71.3),
    ("Grainfather", 23.0, None),
]


def _seed_live_shape(engine):
    """One recipe per equipment row, and a batch on three of them.

    This is the 2026-04-21 import's output: ``equipment.recipe_id`` set on
    every row, no shared library row at all, and the ``(n)`` suffixes the
    importer appended when its own match failed.
    """
    with engine.begin() as conn:
        for index, (name, batch_size, efficiency) in enumerate(LIVE_SHAPE, start=1):
            recipe_id = conn.execute(
                text(
                    "INSERT INTO recipes (name, batch_size, boil_size, boil_time)"
                    " VALUES (:n, :b, :bo, 60) RETURNING id"
                ),
                {"n": "Recipe %d" % index, "b": batch_size, "bo": batch_size * 1.14},
            ).scalar()
            conn.execute(
                text(
                    "INSERT INTO equipment (name, recipe_id, batch_size, boil_size,"
                    " boil_time, tun_volume, trub_chiller_loss, evap_rate,"
                    " calc_boil_volume, top_up_kettle, hop_utilization,"
                    " brewhouse_efficiency)"
                    " VALUES (:n, :r, :b, :bo, 60, :tun, :trub, 0, true, :b, 1, :eff)"
                ),
                {
                    "n": name,
                    "r": recipe_id,
                    "b": batch_size,
                    "bo": batch_size * 1.14,
                    # Identical inside a group, different between groups.
                    "tun": 10 if "70L" in name else (3 if "Grain" in name else None),
                    "trub": 1 if "70L" in name or "Grain" in name else 0,
                    "eff": efficiency,
                },
            )

        # Three batches, each planned on a *different copy* of a pot -- which
        # is the shape that made the #411 incident destructive.
        for batch_number, equipment_name in enumerate(
            ["Brewster Beacon 70L (3)", "Brewster beacon 40 (2)", "Grainfather"],
            start=1,
        ):
            row = conn.execute(
                text("SELECT id, recipe_id FROM equipment WHERE name = :n"),
                {"n": equipment_name},
            ).one()
            conn.execute(
                text(
                    "INSERT INTO batches (batch_name, batch_number, batch_size,"
                    " status, brewer, brew_date, recipe_id, equipment_id)"
                    " VALUES (:n, :num, 20, :s, 'Tester', '2026-09-01', :r, :e)"
                ),
                {
                    "n": "Batch on %s" % equipment_name,
                    "num": batch_number,
                    # NOT NULL with a CHECK since #227.
                    "s": "planning",
                    "r": row.recipe_id,
                    "e": row.id,
                },
            )


# --------------------------------------------------------------------------
# where these three sit
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0077``-``0079`` are still where this module thinks they are.

    This asserted ``CHAIN_HEAD == DROP_PLAN`` while these three were the head.
    ``0080_money_numeric`` (#316) went on top, and the tripwire now lives in
    ``test_money_numeric_postgres``. What is still worth holding here is that
    the three follow ``0076`` directly and in order, with nothing wedged in.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 4] == [PREVIOUS_HEAD, POT_COLS, MERGE, DROP_PLAN]
    assert revisions.index(DROP_PLAN) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# 0077 - the columns
# --------------------------------------------------------------------------


def test_the_capacity_and_the_link_are_added(before_this_release):
    assert "max_volume" not in _columns(before_this_release, "equipment")
    assert "equipment_id" not in _columns(before_this_release, "recipes")

    _alembic(before_this_release, "upgrade", POT_COLS)

    assert "max_volume" in _columns(before_this_release, "equipment")
    assert "equipment_id" in _columns(before_this_release, "recipes")
    # Additive only: nothing merged yet.
    assert _rows(before_this_release, "SELECT count(*) AS n FROM equipment")[0]["n"] == 6


def test_the_recipe_link_sets_null_rather_than_cascading(before_this_release):
    """Deleting a pot must leave the recipe. See ``0077``'s docstring."""
    _alembic(before_this_release, "upgrade", POT_COLS)
    with before_this_release.begin() as conn:
        equipment_id = conn.execute(
            text("SELECT id FROM equipment ORDER BY id LIMIT 1")
        ).scalar()
        recipe_id = conn.execute(
            text("INSERT INTO recipes (name, equipment_id) VALUES ('Linked', :e)"
                 " RETURNING id"),
            {"e": equipment_id},
        ).scalar()
        conn.execute(text("UPDATE equipment SET recipe_id = NULL WHERE id = :e"),
                     {"e": equipment_id})
        conn.execute(text("DELETE FROM equipment WHERE id = :e"), {"e": equipment_id})

    survivor = _rows(
        before_this_release, "SELECT equipment_id FROM recipes WHERE id = :r", r=recipe_id
    )
    assert survivor, "the recipe was deleted with the pot"
    assert survivor[0]["equipment_id"] is None


# --------------------------------------------------------------------------
# 0078 - the merge
# --------------------------------------------------------------------------


def test_six_rows_become_three_pots(before_this_release):
    _alembic(before_this_release, "upgrade", MERGE)

    names = [
        row["name"]
        for row in _rows(before_this_release, "SELECT name FROM equipment ORDER BY id")
    ]
    assert names == [
        "Brewster Beacon 70 L",
        "Brewster Beacon 40 L",
        "Grainfather G30",
    ]


def test_every_recipe_points_at_the_pot_its_copy_described(before_this_release):
    _alembic(before_this_release, "upgrade", MERGE)

    pairs = {
        row["recipe"]: row["pot"]
        for row in _rows(
            before_this_release,
            "SELECT r.name AS recipe, e.name AS pot FROM recipes r"
            " JOIN equipment e ON e.id = r.equipment_id",
        )
    }
    assert pairs == {
        "Recipe 1": "Brewster Beacon 70 L",
        "Recipe 2": "Brewster Beacon 70 L",
        "Recipe 3": "Brewster Beacon 70 L",
        "Recipe 4": "Brewster Beacon 40 L",
        "Recipe 5": "Brewster Beacon 40 L",
        "Recipe 6": "Grainfather G30",
    }


def test_no_batch_loses_the_kettle_it_was_planned_on(before_this_release):
    """The one that matters most.

    ``batches.equipment_id`` is ``ON DELETE SET NULL``, so deleting a duplicate
    before repointing the batch would blank it with no error at all -- which is
    exactly what the #411 incident measured when deleting one archived batch
    silently emptied ``equipment_id`` on 13 others, one of them brewing.
    """
    before = {
        row["batch"]: row["pot"]
        for row in _rows(
            before_this_release,
            "SELECT b.batch_name AS batch, e.name AS pot FROM batches b"
            " JOIN equipment e ON e.id = b.equipment_id",
        )
    }
    assert len(before) == 3

    _alembic(before_this_release, "upgrade", MERGE)

    after = {
        row["batch"]: row["pot"]
        for row in _rows(
            before_this_release,
            "SELECT b.batch_name AS batch, e.name AS pot FROM batches b"
            " JOIN equipment e ON e.id = b.equipment_id",
        )
    }
    assert len(after) == 3, "a batch lost its equipment in the merge"
    # Each batch kept the *same pot*, under its tidied name.
    assert after["Batch on Brewster Beacon 70L (3)"] == "Brewster Beacon 70 L"
    assert after["Batch on Brewster beacon 40 (2)"] == "Brewster Beacon 40 L"
    assert after["Batch on Grainfather"] == "Grainfather G30"


def test_the_capacity_is_filled_in(before_this_release):
    """From the name where it states one, from ``_CANONICAL`` where it does not."""
    _alembic(before_this_release, "upgrade", MERGE)

    capacities = {
        row["name"]: row["max_volume"]
        for row in _rows(before_this_release, "SELECT name, max_volume FROM equipment")
    }
    assert capacities["Brewster Beacon 70 L"] == 70
    assert capacities["Brewster Beacon 40 L"] == 40
    # "Grainfather" states no capacity; the G30 holds 30 L.
    assert capacities["Grainfather G30"] == 30


def test_the_survivor_averages_the_groups_efficiency(before_this_release):
    """Not an arbitrary row's, and not invented: what that brewhouse averaged."""
    _alembic(before_this_release, "upgrade", MERGE)

    efficiencies = {
        row["name"]: row["brewhouse_efficiency"]
        for row in _rows(
            before_this_release, "SELECT name, brewhouse_efficiency FROM equipment"
        )
    }
    assert efficiencies["Brewster Beacon 70 L"] == pytest.approx(
        round((77.7 + 74.7 + 75.0) / 3, 1)
    )
    assert efficiencies["Brewster Beacon 40 L"] == pytest.approx(
        round((74.6 + 71.3) / 2, 1)
    )
    # Every member was NULL: stays NULL, never 0.
    assert efficiencies["Grainfather G30"] is None


def test_the_mismapped_columns_are_put_right(before_this_release):
    """``top_up_kettle`` held a batch size; ``hop_utilization`` a factor (#453)."""
    _alembic(before_this_release, "upgrade", MERGE)

    for row in _rows(
        before_this_release,
        "SELECT name, top_up_kettle, hop_utilization, tun_volume, lauter_deadspace"
        " FROM equipment",
    ):
        assert row["top_up_kettle"] is None, row["name"]
        assert row["hop_utilization"] == 100, row["name"]
        # The dead space moves out of `tun_volume`, where the old importer
        # read it from `mashTunDeadSpace` and stored it.
        assert row["tun_volume"] is None, row["name"]
        if row["name"] == "Brewster Beacon 70 L":
            assert row["lauter_deadspace"] == 10
        elif row["name"] == "Grainfather G30":
            assert row["lauter_deadspace"] == 3


def test_a_group_whose_hardware_disagrees_stops_the_migration(before_this_release):
    """Refuse rather than guess.

    Two rows with one name and different kettles are not copies of one pot, and
    picking a row's numbers would silently change what the brewer's gear is.
    """
    with before_this_release.begin() as conn:
        conn.execute(
            text(
                "UPDATE equipment SET trub_chiller_loss = 7"
                " WHERE name = 'Brewster Beacon 70L (2)'"
            )
        )

    with pytest.raises(Exception) as excinfo:
        _alembic(before_this_release, "upgrade", MERGE)
    assert "Refusing to merge" in str(excinfo.value)
    assert "trub_chiller_loss" in str(excinfo.value)

    # And nothing was deleted on the way to raising.
    assert _rows(before_this_release, "SELECT count(*) AS n FROM equipment")[0]["n"] == 6


def test_the_merge_is_a_no_op_second_time(before_this_release):
    """Re-running a partly applied chain must not merge twice."""
    _alembic(before_this_release, "upgrade", MERGE)
    first = _rows(before_this_release, "SELECT id, name, max_volume FROM equipment"
                  " ORDER BY id")
    _alembic(before_this_release, "downgrade", POT_COLS)
    _alembic(before_this_release, "upgrade", MERGE)
    assert _rows(
        before_this_release, "SELECT id, name, max_volume FROM equipment ORDER BY id"
    ) == first


# --------------------------------------------------------------------------
# 0079 - the columns that described a plan
# --------------------------------------------------------------------------


def test_the_recipes_columns_leave_the_equipment_table(before_this_release):
    _alembic(before_this_release, "upgrade", DROP_PLAN)

    remaining = _columns(before_this_release, "equipment")
    assert not (DROPPED_COLUMNS & remaining), sorted(DROPPED_COLUMNS & remaining)
    assert "max_volume" in remaining
    # The recipe keeps its own copies, which is the point.
    assert {"batch_size", "boil_size", "boil_time"} <= _columns(
        before_this_release, "recipes"
    )


def test_the_downgrade_puts_the_columns_back_from_the_recipe(before_this_release):
    """They were copies, which is why this can be refilled at all.

    What a downgrade cannot restore is the rows ``0078`` deleted -- see that
    revision's docstring. The rollback for this release is the pre-deploy dump.
    """
    _alembic(before_this_release, "upgrade", DROP_PLAN)
    _alembic(before_this_release, "downgrade", MERGE)

    assert DROPPED_COLUMNS <= _columns(before_this_release, "equipment")
    restored = {
        row["name"]: (row["batch_size"], row["boil_time"])
        for row in _rows(
            before_this_release, "SELECT name, batch_size, boil_time FROM equipment"
        )
    }
    # Recipes 1-3 are 50/25/50 L; the lowest on the merged 70 L pot is 25.
    assert restored["Brewster Beacon 70 L"] == (25.0, 60)
    assert restored["Brewster Beacon 40 L"] == (25.0, 60)


def test_the_whole_release_rolls_back_to_the_previous_head(before_this_release):
    """Stopping at ``0076`` is a defined state, not a half-applied one."""
    _alembic(before_this_release, "upgrade", DROP_PLAN)
    _alembic(before_this_release, "downgrade", PREVIOUS_HEAD)

    assert _version(before_this_release) == PREVIOUS_HEAD
    assert "max_volume" not in _columns(before_this_release, "equipment")
    assert "equipment_id" not in _columns(before_this_release, "recipes")
    assert DROPPED_COLUMNS <= _columns(before_this_release, "equipment")
