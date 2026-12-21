"""What ``0099_cider_recipes`` does to a PostgreSQL schema and its rows.

Nullable juice columns on the two fermentable tables, and ``beverage_type``
on ``beer_styles`` with its CHECK. Worth proving on a real server: every
existing fermentable row keeps every value and reads as before (the new
columns are NULL); every existing style becomes a beer style except the ones
under a cider heading, which become cider styles; no other column of any of
the three tables changes through upgrade, downgrade and upgrade again; a
second run is harmless; the downgrade removes exactly what the upgrade added.

The parent revision is read from the migration itself, so re-pointing its
``down_revision`` (another revision merged first) needs no change here.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from Database.enums import BEVERAGE_TYPES
from modules.beverage_types import style_beverage_type

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0099 tests",
)

BACKEND = Path(__file__).resolve().parents[2]
REVISION = "0099_cider_recipes"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0099", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Whatever the revision sits on: ``0097`` as written, another revision if one
#: was merged first.
PREVIOUS = _migration().down_revision

#: table -> the columns the revision adds to it
ADDED = {
    "recipe_fermentables": ("amount_is_weight", "pasteurised", "has_preservatives"),
    "inventory_fermentables": ("pasteurised", "has_preservatives"),
    "beer_styles": ("beverage_type",),
}
STYLE_CHECK = "ck_beer_styles_beverage_type"

#: name -> the heading it is stored under, as the guideline pages spell them
STYLES = {
    "American IPA": "IPA",
    "Tannic Cider": "Cider Styles",
    "Fruited Cider": "Cider Styles",
    "Traditional Perry": "Perry Style",
    "House Ale": None,
    "Wood-Aged Beer": "Specialty Beer",
}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0099_%s" % uuid.uuid4().hex[:10]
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
    from alembic import command
    from alembic.config import Config

    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _columns(engine, table):
    with engine.connect() as conn:
        return {
            row[0]: (row[1], row[2], row[3])
            for row in conn.execute(
                text(
                    "SELECT column_name, data_type, is_nullable, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = :t"
                ),
                {"t": table},
            )
        }


def _check(engine):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname = 'beer_styles' AND c.conname = :n "
                "AND c.contype = 'c'"
            ),
            {"n": STYLE_CHECK},
        ).scalar()


def _checksum(engine, table):
    """Every column ``table`` had before ``0099``, every row, in id order."""
    minus = " ".join("- '%s'" % column for column in ADDED[table])
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(r) %s)::text), "
                "'' ORDER BY id)), count(*) FROM %s r" % (minus, table)
            )
        ).one()


def _style_types(engine):
    with engine.connect() as conn:
        return dict(
            conn.execute(text("SELECT name, beverage_type FROM beer_styles")).all()
        )


@pytest.fixture
def seeded(pg_engine):
    """The parent revision with fermentables and styles of every kind."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Pale', false, 23) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO recipe_fermentables "
                "(recipe_id, name, type, amount, potential, yield_, color, not_fermentable) "
                "VALUES (:r, 'Pale malt', 'Grain', 5.0, 1.037, 80, 3.0, NULL), "
                "(:r, 'Lactose', 'Sugar', 0.5, NULL, 76, 0, true), "
                "(:r, 'Bare', NULL, NULL, NULL, NULL, NULL, NULL)"
            ),
            {"r": recipe},
        )
        batch = conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                "batch_size, status, brewer, brew_date) VALUES "
                "(:r, 'Pale #1', 1, 23, 'fermenting', 'Brewer', '2026-12-06') "
                "RETURNING id"
            ),
            {"r": recipe},
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO inventory_fermentables "
                "(batch_id, name, type, amount, potential, amount_is_weight) "
                "VALUES (:b, 'Pale malt', 'Grain', 5.0, 1.037, true), "
                "(:b, 'Lactose', 'Sugar', 0.5, NULL, NULL)"
            ),
            {"b": batch},
        )
        for name, heading in STYLES.items():
            conn.execute(
                text(
                    "INSERT INTO beer_styles (name, subcategory, abv_min, abv_max, is_custom) "
                    "VALUES (:n, :h, 3, 10, :c)"
                ),
                {"n": name, "h": heading, "c": name == "House Ale"},
            )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    """Not a head tripwire: whichever of two revisions merges second moves up."""
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_the_migration_and_the_importer_tag_by_the_same_words():
    """A style the migration tags is one a later import would tag, and no other."""
    migration = _migration()
    where, params = migration._cider_heading_filter()
    assert where.count("LIKE") == len(params) > 0
    for name, heading in STYLES.items():
        by_sql = any(
            pattern.strip("%") in (heading or "").lower() for pattern in params.values()
        )
        assert by_sql == (style_beverage_type(heading) == "cider"), name


@needs_postgres
def test_upgrade_adds_the_columns_and_touches_nothing_else(seeded):
    before = {table: _checksum(seeded, table) for table in ADDED}
    assert before["recipe_fermentables"][1] == 3
    assert before["inventory_fermentables"][1] == 2
    assert before["beer_styles"][1] == len(STYLES)

    _alembic(seeded, "upgrade", REVISION)

    for table in ("recipe_fermentables", "inventory_fermentables"):
        columns = _columns(seeded, table)
        for column in ADDED[table]:
            assert columns[column] == ("boolean", "YES", None), (table, column)
        with seeded.connect() as conn:
            for column in ADDED[table]:
                assert conn.execute(
                    text("SELECT count(*) FROM %s WHERE %s IS NOT NULL" % (table, column))
                ).scalar() == 0
    assert _columns(seeded, "beer_styles")["beverage_type"] == (
        "character varying", "NO", "'beer'::character varying",
    )
    for table in ADDED:
        assert _checksum(seeded, table) == before[table]
    # The batch copy's own flag, there since long before, is as it was.
    with seeded.connect() as conn:
        assert conn.execute(
            text("SELECT amount_is_weight FROM inventory_fermentables ORDER BY id")
        ).scalars().all() == [True, None]


@needs_postgres
def test_styles_under_a_cider_heading_become_cider_styles(seeded):
    _alembic(seeded, "upgrade", REVISION)

    assert _style_types(seeded) == {
        "American IPA": "beer",
        "Tannic Cider": "cider",
        "Fruited Cider": "cider",
        "Traditional Perry": "cider",
        "House Ale": "beer",
        "Wood-Aged Beer": "beer",
    }


@needs_postgres
def test_the_check_holds_a_style_to_the_known_types(seeded):
    _alembic(seeded, "upgrade", REVISION)

    definition = _check(seeded)
    assert definition is not None
    for value in BEVERAGE_TYPES:
        assert "'%s'" % value in definition
    for statement in (
        "UPDATE beer_styles SET beverage_type = 'sake'",
        "UPDATE beer_styles SET beverage_type = NULL",
    ):
        with pytest.raises(IntegrityError):
            with seeded.begin() as conn:
                conn.execute(text(statement))
    with seeded.begin() as conn:
        conn.execute(text("INSERT INTO beer_styles (name) VALUES ('New, no type named')"))
    assert _style_types(seeded)["New, no type named"] == "beer"


@needs_postgres
def test_a_second_upgrade_is_harmless_and_keeps_a_changed_tag(seeded):
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        # Somebody decided this one is a beer style after all, and that one a cider.
        conn.execute(text("UPDATE beer_styles SET beverage_type = 'cider' WHERE name = 'House Ale'"))
    before = _style_types(seeded)

    _alembic(seeded, "upgrade", REVISION)

    assert _style_types(seeded) == before


@needs_postgres
def test_the_downgrade_removes_exactly_what_was_added(seeded):
    before = {table: _checksum(seeded, table) for table in ADDED}
    columns_before = {table: set(_columns(seeded, table)) for table in ADDED}
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE recipe_fermentables SET amount_is_weight = false, "
                "pasteurised = true, has_preservatives = false WHERE name = 'Bare'"
            )
        )

    _alembic(seeded, "downgrade", PREVIOUS)

    assert _check(seeded) is None
    for table in ADDED:
        assert set(_columns(seeded, table)) == columns_before[table]
        assert _checksum(seeded, table) == before[table]

    _alembic(seeded, "upgrade", REVISION)
    for table in ADDED:
        assert set(ADDED[table]) <= set(_columns(seeded, table))
        assert _checksum(seeded, table) == before[table]
    assert _check(seeded) is not None
    assert _style_types(seeded)["Tannic Cider"] == "cider"


@needs_postgres
def test_the_chain_from_empty_ends_with_the_columns(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    for table, columns in ADDED.items():
        assert set(columns) <= set(_columns(pg_engine, table))
    assert _check(pg_engine) is not None
