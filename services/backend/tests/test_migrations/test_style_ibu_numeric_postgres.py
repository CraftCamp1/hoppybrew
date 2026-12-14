"""What ``0085_style_ibu_numeric`` does to a PostgreSQL schema and its rows (#550).

``0085`` turns ``beer_styles.ibu_min`` / ``ibu_max`` from ``integer`` into
``numeric(6, 2)``. What is worth proving on a real server:

- both columns arrive as ``numeric(6, 2)``, still nullable, and take 7.5;
- every existing value is the same number afterwards, NULLs included, and
  nothing else in ``beer_styles`` changes;
- a value that would not fit stops the upgrade before anything is altered;
- a second run is harmless;
- the downgrade puts ``integer`` back, rounding a half IBU and saying so.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #550 "
    "IBU column migration tests",
)

IBU = "0085_style_ibu_numeric"
PREVIOUS_HEAD = "0084_image_refresh_attempt"
CHAIN_HEAD = chain_head()

NUMERIC = ("numeric", 6, 2, "YES")
INTEGER = ("integer", 32, 0, "YES")


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_styleibu_%s" % uuid.uuid4().hex[:10]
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


def _version(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _columns(engine):
    """``{column: (data_type, precision, scale, is_nullable)}`` for the two IBU columns."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT column_name, data_type, numeric_precision, numeric_scale, "
                "is_nullable FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'beer_styles' "
                "AND column_name IN ('ibu_min', 'ibu_max')"
            )
        ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


def _ibus(engine):
    with engine.connect() as conn:
        return [
            tuple(row)
            for row in conn.execute(
                text("SELECT ibu_min, ibu_max FROM beer_styles ORDER BY id")
            )
        ]


def _others_checksum(engine):
    """Every column of ``beer_styles`` but the two IBU ones, every row."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(s) - 'ibu_min' - 'ibu_max')::text), '' "
                "ORDER BY id)), count(*) FROM beer_styles s"
            )
        ).one()


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, with three styles: both ends, one end, none."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        source = conn.execute(
            text(
                "INSERT INTO style_guideline_sources (name, is_active) "
                "VALUES ('BJCP 2021', true) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO beer_styles (guideline_source_id, name, is_custom, "
                "ibu_min, ibu_max, abv_min, description) VALUES "
                "(:s, 'American IPA', false, 40, 70, 5.5, 'Hoppy'), "
                "(:s, 'Berliner Weisse', false, 3, NULL, 2.8, NULL), "
                "(:s, 'Gruit', true, NULL, NULL, NULL, 'Mine')"
            ),
            {"s": source},
        )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0085`` follows ``0084`` directly, with nothing wedged in.

    This was the head tripwire until ``0086_profile_owners`` (#447) went on
    top; the tripwire now lives in ``test_profile_owners_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, IBU]
    assert revisions.index(IBU) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_upgrade_makes_both_columns_numeric_and_the_downgrade_puts_integer_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == {"ibu_min": INTEGER, "ibu_max": INTEGER}

    _alembic(pg_engine, "upgrade", IBU)
    assert _columns(pg_engine) == {"ibu_min": NUMERIC, "ibu_max": NUMERIC}
    assert _version(pg_engine) == IBU

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == {"ibu_min": INTEGER, "ibu_max": INTEGER}
    assert _version(pg_engine) == PREVIOUS_HEAD


def test_a_half_ibu_is_kept_after_the_upgrade(seeded):
    _alembic(seeded, "upgrade", IBU)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE beer_styles SET ibu_min = 7.5 WHERE name = 'Berliner Weisse'"))
    assert _ibus(seeded)[1] == (Decimal("7.50"), None)


# --------------------------------------------------------------------------
# the rows that were already there
# --------------------------------------------------------------------------


def test_existing_values_are_the_same_numbers_and_nothing_else_changes(seeded):
    before = _others_checksum(seeded)
    assert before[1] == 3
    assert _ibus(seeded) == [(40, 70), (3, None), (None, None)]

    _alembic(seeded, "upgrade", IBU)
    assert _ibus(seeded) == [(Decimal("40"), Decimal("70")), (Decimal("3"), None), (None, None)]
    assert _others_checksum(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _ibus(seeded) == [(40, 70), (3, None), (None, None)]
    assert _others_checksum(seeded) == before


def test_a_value_that_would_not_fit_stops_the_upgrade_before_any_change(seeded):
    with seeded.begin() as conn:
        conn.execute(text("UPDATE beer_styles SET ibu_max = 10000 WHERE name = 'American IPA'"))

    with pytest.raises(RuntimeError, match=r"beer_styles\.ibu_max: 1 value\(s\) do not fit"):
        _alembic(seeded, "upgrade", IBU)

    assert _columns(seeded) == {"ibu_min": INTEGER, "ibu_max": INTEGER}
    assert _version(seeded) == PREVIOUS_HEAD


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless_and_keeps_the_decimals(seeded):
    _alembic(seeded, "upgrade", IBU)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE beer_styles SET ibu_min = 7.5 WHERE name = 'Berliner Weisse'"))
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD})

    _alembic(seeded, "upgrade", IBU)

    assert _ibus(seeded)[1] == (Decimal("7.50"), None)
    assert _version(seeded) == IBU


def test_the_downgrade_rounds_a_half_ibu_and_says_so(seeded, caplog):
    _alembic(seeded, "upgrade", IBU)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE beer_styles SET ibu_min = 7.5 WHERE name = 'Berliner Weisse'"))

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _ibus(seeded)[1] == (8, None)
    assert "rounding 1 beer_styles.ibu_min value(s)" in caplog.text
