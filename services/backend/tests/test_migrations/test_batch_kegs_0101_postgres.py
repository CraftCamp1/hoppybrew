"""What ``0101_batch_kegs`` does to a PostgreSQL schema and its rows.

One new table, ``batch_kegs``: the kegs a batch was packaged into. Worth
proving on a real server: the table has the columns, the foreign key and the
two indexes the model says, and no unique or CHECK constraint; deleting a
batch deletes its kegs and only its; nothing in ``batches`` changes through
upgrade, downgrade and upgrade again (no backfill: a packaged batch keeps its
one total and gets no rows); a second run is harmless; the downgrade removes
exactly what the upgrade added.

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
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

import Database.Models as models

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0101 tests",
)

REVISION = "0101_batch_kegs"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0101", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Whatever the revision sits on: ``0100`` as written, another revision if one
#: was merged first.
PREVIOUS = _migration().down_revision

KEGS = "batch_kegs"

#: column -> (data type, nullable, has a default)
KEG_COLUMNS = {
    "id": ("integer", "NO", True),
    "batch_id": ("integer", "NO", False),
    "position": ("integer", "NO", False),
    "label": ("character varying", "YES", False),
    "size_l": ("double precision", "NO", False),
    "volume_l": ("double precision", "NO", False),
    "created_at": ("timestamp with time zone", "NO", True),
}
KEG_INDEXES = {
    "ix_batch_kegs_id": ["id"],
    "ix_batch_kegs_batch_id": ["batch_id"],
}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0101_%s" % uuid.uuid4().hex[:10]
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


def _tables(engine):
    return set(inspect(engine).get_table_names())


def _columns(engine, table):
    with engine.connect() as conn:
        return {
            row[0]: (row[1], row[2], row[3] is not None)
            for row in conn.execute(
                text(
                    "SELECT column_name, data_type, is_nullable, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = :t"
                ),
                {"t": table},
            )
        }


def _batches(engine):
    """Every batch in id order, whole: the revision must not change one."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5(to_jsonb(b)::text), '' ORDER BY id)), "
                "count(*) FROM batches b"
            )
        ).one()


def _constraints(engine, table, kind):
    """``{name: definition}`` of the ``kind`` constraints ('f', 'u', 'c', 'p')."""
    with engine.connect() as conn:
        return dict(
            conn.execute(
                text(
                    "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE t.relname = :t AND c.contype = :k"
                ),
                {"t": table, "k": kind},
            ).all()
        )


@pytest.fixture
def seeded(pg_engine):
    """The parent revision with a kegged, a bottled and a fermenting batch."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Pale', true, 50) RETURNING id"
            )
        ).scalar()
        rows = [
            ("Kegged", "conditioning", "keg", 47.5),
            ("Bottled", "conditioning", "bottles", 19.0),
            ("In the fermenter", "fermenting", None, None),
        ]
        for number, (name, status, package, volume) in enumerate(rows, 1):
            conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, package_type, "
                    "packaged_volume_l) VALUES (:r, :n, :num, 50, :s, 'Brewer', "
                    "'2026-10-01', :p, :v)"
                ),
                {"r": recipe, "n": name, "num": number, "s": status,
                 "p": package, "v": volume},
            )
    return pg_engine


def _batch_id(engine, name):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT id FROM batches WHERE batch_name = :n"), {"n": name}
        ).scalar()


def _keg(conn, batch_id, position, size_l=19.0, volume_l=19.0, label=None):
    return conn.execute(
        text(
            "INSERT INTO batch_kegs (batch_id, position, label, size_l, volume_l) "
            "VALUES (:b, :p, :l, :s, :v) RETURNING id"
        ),
        {"b": batch_id, "p": position, "l": label, "s": size_l, "v": volume_l},
    ).scalar()


def _count(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM batch_kegs")).scalar()


def test_this_revision_sits_right_after_its_parent():
    """Not a head tripwire: whichever of two revisions merges second moves up."""
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_the_model_is_the_table_this_file_describes():
    """So the columns proved below are the ones the application writes."""
    table = models.BatchKeg.__table__
    assert table.name == KEGS
    assert set(table.columns.keys()) == set(KEG_COLUMNS)
    assert {index.name: [c.name for c in index.columns] for index in table.indexes} == (
        KEG_INDEXES
    )
    assert table.c.label.type.length == 64
    for column, (_, nullable, _) in KEG_COLUMNS.items():
        if column != "id":
            assert table.c[column].nullable == (nullable == "YES"), column


@needs_postgres
def test_upgrade_adds_the_table_and_touches_no_batch(seeded):
    tables_before = _tables(seeded)
    before = _batches(seeded)
    assert KEGS not in tables_before

    _alembic(seeded, "upgrade", REVISION)

    assert _tables(seeded) - tables_before == {KEGS}
    assert _columns(seeded, KEGS) == KEG_COLUMNS
    # No backfill: a packaged batch keeps its one total and has no rows.
    assert _count(seeded) == 0
    assert _batches(seeded) == before


@needs_postgres
def test_the_table_has_its_key_and_indexes_and_no_other_constraint(seeded):
    _alembic(seeded, "upgrade", REVISION)
    foreign = _constraints(seeded, KEGS, "f")
    assert list(foreign.values()) == [
        "FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE"
    ]
    assert _constraints(seeded, KEGS, "u") == {}
    assert _constraints(seeded, KEGS, "c") == {}
    assert {
        index["name"]: index["column_names"]
        for index in inspect(seeded).get_indexes(KEGS)
    } == KEG_INDEXES


@needs_postgres
def test_a_keg_needs_a_batch_a_place_and_its_two_volumes(seeded):
    _alembic(seeded, "upgrade", REVISION)
    batch = _batch_id(seeded, "Kegged")
    with seeded.begin() as conn:
        keg = _keg(conn, batch, 1, label="The short one", volume_l=9.5)
        row = conn.execute(
            text(
                "SELECT position, label, size_l, volume_l, created_at IS NOT NULL "
                "FROM batch_kegs WHERE id = :k"
            ),
            {"k": keg},
        ).one()
    assert tuple(row) == (1, "The short one", 19.0, 9.5, True)
    for statement in (
        "INSERT INTO batch_kegs (position, size_l, volume_l) VALUES (1, 19, 19)",
        "INSERT INTO batch_kegs (batch_id, size_l, volume_l) VALUES (%d, 19, 19)" % batch,
        "INSERT INTO batch_kegs (batch_id, position, volume_l) VALUES (%d, 1, 19)" % batch,
        "INSERT INTO batch_kegs (batch_id, position, size_l) VALUES (%d, 1, 19)" % batch,
        "INSERT INTO batch_kegs (batch_id, position, size_l, volume_l) "
        "VALUES (999999, 1, 19, 19)",
    ):
        with pytest.raises(IntegrityError):
            with seeded.begin() as conn:
                conn.execute(text(statement))
    assert _count(seeded) == 1


@needs_postgres
def test_deleting_a_batch_deletes_its_kegs_and_only_its(seeded):
    _alembic(seeded, "upgrade", REVISION)
    kegged = _batch_id(seeded, "Kegged")
    other = _batch_id(seeded, "In the fermenter")
    with seeded.begin() as conn:
        for position in (1, 2, 3):
            _keg(conn, kegged, position)
        kept = _keg(conn, other, 1)
        conn.execute(text("DELETE FROM batches WHERE id = :b"), {"b": kegged})
    with seeded.connect() as conn:
        left = conn.execute(text("SELECT id FROM batch_kegs")).scalars().all()
    assert left == [kept]


@needs_postgres
def test_a_second_upgrade_is_harmless_and_keeps_the_kegs(seeded):
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        _keg(conn, _batch_id(seeded, "Kegged"), 1)
    before = _columns(seeded, KEGS)

    # Back to the parent on paper only, then up again: the table is there.
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)

    assert _columns(seeded, KEGS) == before
    assert _count(seeded) == 1


@needs_postgres
def test_a_missing_index_is_put_back_by_a_re_run(seeded):
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text("DROP INDEX ix_batch_kegs_batch_id"))
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert set(KEG_INDEXES) == {
        index["name"] for index in inspect(seeded).get_indexes(KEGS)
    }


@needs_postgres
def test_the_downgrade_removes_exactly_what_was_added(seeded):
    tables_before = _tables(seeded)
    before = _batches(seeded)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        _keg(conn, _batch_id(seeded, "Kegged"), 1)

    _alembic(seeded, "downgrade", PREVIOUS)

    assert _tables(seeded) == tables_before
    # The batches keep their total; only the rows that itemised it are gone.
    assert _batches(seeded) == before
    with seeded.connect() as conn:
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            == PREVIOUS
        )

    _alembic(seeded, "upgrade", REVISION)
    assert _count(seeded) == 0
    assert _batches(seeded) == before


@needs_postgres
def test_a_second_downgrade_is_harmless(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})

    _alembic(seeded, "downgrade", PREVIOUS)

    assert KEGS not in _tables(seeded)


@needs_postgres
def test_the_chain_from_empty_ends_with_the_table(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    assert _columns(pg_engine, KEGS) == KEG_COLUMNS
    assert set(KEG_INDEXES) == {
        index["name"] for index in inspect(pg_engine).get_indexes(KEGS)
    }
