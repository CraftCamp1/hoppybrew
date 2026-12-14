"""What ``0092_colour_source`` does to a PostgreSQL schema and its rows (#558).

On a database at ``0091`` holding recipes, malts and batch malts with
fractional colours:

- the three marker columns arrive as the model declares them (VARCHAR(20)
  NULL), NULL on every existing row, and go again on the downgrade;
- no other column of the three tables changes, either way (row checksums);
- the colour columns are DOUBLE PRECISION before and after (#558 item 2 was
  ``0089``), so 1.6 SRM, 80.516 SRM and 0.81 stay exactly those numbers;
- a second run is harmless in both directions;
- ``tools.repair_colour_scale`` runs on PostgreSQL at the head (its ``--apply``
  takes ``FOR UPDATE`` locks), converts what it should and is idempotent.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "0092_colour_source migration tests",
)

REVISION = "0092_colour_source"
PREVIOUS = "0091_order_vat_currency"

MARKERS = {
    "recipe_fermentables": "color_source",
    "inventory_fermentables": "color_source",
    "recipes": "est_color_source",
}
COLOUR_COLUMNS = (
    ("recipe_fermentables", "color"),
    ("inventory_fermentables", "color"),
    ("recipes", "est_color"),
)

# name, type, version, colour, display_color: a BeerXML import from before
# #557 (Lovibond as the file gave it) and a Brewfather malt (SRM, decimals).
MALTS = (
    ("Crystal 60", "Grain", 1, 60.0, None),
    ("Light LME", "Extract", 1, 8.0, None),
    ("Pilsner", "Grain", None, 1.6, None),
    ("Caramel 200", "Grain", None, 101.52, None),
    ("Roast", "Grain", 1, 300.0, "300.0 L"),
    ("Sugar", "Sugar", None, None, None),
)


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_colour_source_%s" % uuid.uuid4().hex[:10]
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


def _column(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type, character_maximum_length, is_nullable "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()


def _checksums(engine):
    """Every row of the three tables, without the marker columns."""
    sums = {}
    with engine.connect() as conn:
        for table, marker in MARKERS.items():
            present = _column(engine, table, marker) is not None
            minus = " - '%s'" % marker if present else ""
            sums[table] = conn.execute(
                text(
                    "SELECT md5(string_agg(md5((to_jsonb(t)%s)::text), '' ORDER BY id)), "
                    "count(*) FROM %s t" % (minus, table)
                )
            ).one()
    return sums


def _colours(engine):
    with engine.connect() as conn:
        return {
            (table, column): conn.execute(
                text('SELECT "%s" FROM %s ORDER BY id' % (column, table))
            ).scalars().all()
            for table, column in COLOUR_COLUMNS
        }


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        def recipe(name, est_color=None, is_batch=False, origin=None, shape="beerxml"):
            # What each writer left in the four estimate columns.
            estimates = {
                "beerxml": (1.060, None, None, None),
                "form": (0.0, 0.0, 0.0, ""),
                "brewfather": (1.052, 1.010, 5.5, "Tinseth"),
            }[shape]
            return conn.execute(
                text(
                    "INSERT INTO recipes (name, version, is_batch, batch_size, "
                    "origin_recipe_id, est_color, est_og, est_fg, est_abv, ibu_method) "
                    "VALUES (:n, 1, :b, 20, :o, :c, :og, :fg, :abv, :m) RETURNING id"
                ),
                {
                    "n": name, "b": is_batch, "o": origin, "c": est_color,
                    "og": estimates[0], "fg": estimates[1], "abv": estimates[2],
                    "m": estimates[3],
                },
            ).scalar()

        imported = recipe("Imported stout", 35.0)
        typed = recipe("Typed pale", 18.0, shape="form")
        recipe("From Brewfather", 6.4, shape="brewfather")
        snapshot = recipe("Imported stout", 35.0, is_batch=True, origin=imported)
        # 0081 dated new recipes from the deploy on; these stand for rows from
        # before it, as every recipe on live from the 2021-2025 import does.
        conn.execute(text("UPDATE recipes SET created_at = NULL"))
        for recipe_id in (imported, snapshot):
            for name, kind, version, colour, display in MALTS:
                conn.execute(
                    text(
                        "INSERT INTO recipe_fermentables (recipe_id, name, type, "
                        "version, color, display_color, amount) "
                        "VALUES (:r, :n, :t, :v, :c, :d, 1.0)"
                    ),
                    {"r": recipe_id, "n": name, "t": kind, "v": version, "c": colour, "d": display},
                )
        batch = conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date) VALUES (:r, 'Stout', 1, 20, 'planning', "
                "'Brewer', '2026-12-01') RETURNING id"
            ),
            {"r": snapshot},
        ).scalar()
        for name, kind, _version, colour, _display in MALTS:
            conn.execute(
                text(
                    "INSERT INTO inventory_fermentables (batch_id, name, type, color, "
                    "amount) VALUES (:b, :n, :t, :c, 1.0)"
                ),
                {"b": batch, "n": name, "t": kind, "c": colour},
            )
        conn.execute(
            text("UPDATE inventory_fermentables SET color = 0.81 WHERE name = 'Sugar'")
        )
    pg_engine.ids = {"imported": imported, "typed": typed, "snapshot": snapshot}
    return pg_engine


def test_the_markers_arrive_null_and_nothing_else_changes(seeded):
    for table, column in COLOUR_COLUMNS:
        assert _column(seeded, table, column)[0] == "double precision"
    before, colours = _checksums(seeded), _colours(seeded)
    assert 1.6 in colours[("recipe_fermentables", "color")]
    assert 0.81 in colours[("inventory_fermentables", "color")]

    _alembic(seeded, "upgrade", REVISION)

    for table, column in MARKERS.items():
        assert _column(seeded, table, column) == ("character varying", 20, "YES")
        with seeded.connect() as conn:
            assert conn.execute(
                text('SELECT count(*) FROM %s WHERE "%s" IS NOT NULL' % (table, column))
            ).scalar() == 0
    for table, column in COLOUR_COLUMNS:
        assert _column(seeded, table, column)[0] == "double precision"
    assert _checksums(seeded) == before
    assert _colours(seeded) == colours


def test_runs_twice_and_goes_back_exactly(seeded):
    before, colours = _checksums(seeded), _colours(seeded)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS})
    _alembic(seeded, "upgrade", REVISION)  # over columns that are there already

    with seeded.begin() as conn:
        conn.execute(text("UPDATE recipes SET est_color_source = 'entered'"))
    _alembic(seeded, "downgrade", PREVIOUS)
    for table, column in MARKERS.items():
        assert _column(seeded, table, column) is None
    assert _checksums(seeded) == before
    assert _colours(seeded) == colours

    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS})
    _alembic(seeded, "downgrade", "0090_rounding_leftovers")  # nothing of 0092 left to drop
    _alembic(seeded, "upgrade", REVISION)
    assert all(_column(seeded, t, c) for t, c in MARKERS.items())


def test_the_models_and_the_upgraded_schema_agree(pg_engine):
    """``alembic check`` at the head: autogenerate finds nothing."""
    from modules.schema_manager import schema_diff

    _alembic(pg_engine, "upgrade", chain_head())
    with pg_engine.connect() as conn:
        assert schema_diff(conn) == []


def test_the_repair_tool_runs_on_postgres_and_twice_is_once(seeded):
    from modules.colour import ebc_to_srm, lovibond_to_srm
    from tools import repair_colour_scale as cli

    _alembic(seeded, "upgrade", chain_head())
    ids = seeded.ids
    with Session(seeded) as session:
        plan = cli.make_plan(session, for_update=True)
        written = cli.write_plan(session, plan)
        session.commit()
    # Crystal 60 and Roast converted, Light LME marked, in the recipe and its
    # snapshot; the Brewfather malts (no version) are not BeerXML's.
    assert written == {"library": 0, "fermentables": 6, "batch_rows": 3, "colours": 1}

    with seeded.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT recipe_id, name, color, color_source FROM recipe_fermentables "
                "ORDER BY id"
            )
        ).all()
        batch_rows = dict(
            conn.execute(
                text("SELECT name, color_source FROM inventory_fermentables")
            ).all()
        )
        typed = conn.execute(
            text("SELECT est_color, est_color_source FROM recipes WHERE id = :i"),
            {"i": ids["typed"]},
        ).one()
    by_name = {(r, n): (c, s) for r, n, c, s in rows}
    for recipe_id in (ids["imported"], ids["snapshot"]):
        assert by_name[(recipe_id, "Crystal 60")] == (
            pytest.approx(lovibond_to_srm(60)), "beerxml-repaired"
        )
        assert by_name[(recipe_id, "Roast")][1] == "beerxml-repaired"
        assert by_name[(recipe_id, "Light LME")] == (8.0, "beerxml")
        assert by_name[(recipe_id, "Pilsner")] == (1.6, None)
    assert batch_rows == {
        "Crystal 60": "beerxml-repaired", "Roast": "beerxml-repaired",
        "Light LME": "beerxml", "Pilsner": None, "Caramel 200": None, "Sugar": None,
    }
    assert typed == (pytest.approx(ebc_to_srm(18.0)), "entered-repaired")

    before = _checksums(seeded), _colours(seeded)
    with Session(seeded) as session:
        again = cli.write_plan(session, cli.make_plan(session, for_update=True))
        session.commit()
    assert again == {"library": 0, "fermentables": 0, "batch_rows": 0, "colours": 0}
    assert (_checksums(seeded), _colours(seeded)) == before


def test_this_release_is_still_in_the_chain():
    """``0092`` follows ``0091`` and is at or before the head.

    This was the head tripwire until ``0093_product_taxonomy`` (#711) went
    on top; the tripwire now lives in ``test_product_taxonomy_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS)
    assert revisions[start:start + 2] == [PREVIOUS, REVISION]
    assert revisions.index(REVISION) <= revisions.index(chain_head())
