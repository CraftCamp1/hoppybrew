"""What ``0100_cider_batches`` does to a PostgreSQL schema and its rows.

A new table, ``batch_steps``, and a nullable ``stage`` on
``inventory_fermentables``. Worth proving on a real server: the table has the
columns, the two foreign keys and the three indexes the model says, and no
unique or CHECK constraint that would hold a step to a list or to once per
batch; deleting a batch deletes its step records, and deleting the task of a
step's wait leaves the record and clears its link; every existing fermentable
row keeps every value and has no stage; nothing in ``batches`` or
``batch_tasks`` changes through upgrade, downgrade and upgrade again; a second
run is harmless; the downgrade removes exactly what the upgrade added.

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

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0100 tests",
)

BACKEND = Path(__file__).resolve().parents[2]
REVISION = "0100_cider_batches"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0100", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Whatever the revision sits on: ``0099`` as written, another revision if one
#: was merged first.
PREVIOUS = _migration().down_revision

STEPS = "batch_steps"
FERMENTABLES = "inventory_fermentables"
STAGE = "stage"

#: column -> (data type, nullable, has a default)
STEP_COLUMNS = {
    "id": ("integer", "NO", True),
    "batch_id": ("integer", "NO", False),
    "step_key": ("character varying", "NO", False),
    "done_at": ("timestamp with time zone", "NO", False),
    "wait_hours": ("double precision", "YES", False),
    "volume_before_l": ("double precision", "YES", False),
    "gravity_before": ("double precision", "YES", False),
    "gravity_after": ("double precision", "YES", False),
    "notes": ("text", "YES", False),
    "task_id": ("integer", "YES", False),
    "created_at": ("timestamp with time zone", "NO", True),
    "updated_at": ("timestamp with time zone", "NO", True),
}
STEP_INDEXES = {
    "ix_batch_steps_id": ["id"],
    "ix_batch_steps_batch_id": ["batch_id"],
    "ix_batch_steps_batch_step": ["batch_id", "step_key"],
}

#: Tables the revision must leave exactly as they were, whatever it adds.
UNTOUCHED = ("batches", "batch_tasks", "recipe_fermentables")


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0100_%s" % uuid.uuid4().hex[:10]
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


def _checksum(engine, table, minus=()):
    """Every row of ``table`` in id order, without the ``minus`` columns."""
    without = " ".join("- '%s'" % column for column in minus)
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(r) %s)::text), "
                "'' ORDER BY id)), count(*) FROM %s r" % (without, table)
            )
        ).one()


def _snapshot(engine):
    """Checksums of everything the revision must not change."""
    out = {table: _checksum(engine, table) for table in UNTOUCHED}
    out[FERMENTABLES] = _checksum(engine, FERMENTABLES, minus=(STAGE,))
    return out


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
    """The parent revision with a batch, its fermentables and two tasks."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size, beverage_type) "
                "VALUES ('Dry Cider', false, 20, 'cider') RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO recipe_fermentables "
                "(recipe_id, name, type, amount, potential, amount_is_weight, stage) "
                "VALUES (:r, 'Apple juice', 'Juice', 20, 1.05, false, 'fermentation')"
            ),
            {"r": recipe},
        )
        for number in (1, 2):
            batch = conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, beverage_type) VALUES "
                    "(:r, :n, :i, 20, 'brewing', 'Brewer', '2026-12-21', 'cider') "
                    "RETURNING id"
                ),
                {"r": recipe, "n": "Cider #%d" % number, "i": number},
            ).scalar()
            conn.execute(
                text(
                    "INSERT INTO inventory_fermentables "
                    "(batch_id, name, type, amount, potential, amount_is_weight, "
                    "pasteurised) VALUES "
                    "(:b, 'Apple juice', 'Juice', 20, 1.05, false, true), "
                    "(:b, 'Table sugar', 'Sugar', 1, NULL, NULL, NULL)"
                ),
                {"b": batch},
            )
            conn.execute(
                text(
                    "INSERT INTO batch_tasks (batch_id, title, is_milestone, sort_order) "
                    "VALUES (:b, 'Order juice', false, 0)"
                ),
                {"b": batch},
            )
    return pg_engine


def _ids(engine, table):
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM %s ORDER BY id" % table)).scalars().all()


def _record(conn, batch_id, step_key, task_id=None, done_at="2026-12-21T18:30:00+00:00"):
    return conn.execute(
        text(
            "INSERT INTO batch_steps (batch_id, step_key, done_at, wait_hours, task_id) "
            "VALUES (:b, :k, :d, 24, :t) RETURNING id"
        ),
        {"b": batch_id, "k": step_key, "d": done_at, "t": task_id},
    ).scalar()


def test_this_revision_sits_right_after_its_parent():
    """Not a head tripwire: whichever of two revisions merges second moves up."""
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_the_model_is_the_table_this_file_describes():
    """So the columns proved below are the ones the application writes."""
    table = models.BatchStep.__table__
    assert table.name == STEPS
    assert set(table.columns.keys()) == set(STEP_COLUMNS)
    assert {index.name: [c.name for c in index.columns] for index in table.indexes} == (
        STEP_INDEXES
    )
    assert table.c.step_key.type.length == 32
    for column, (_, nullable, _) in STEP_COLUMNS.items():
        if column != "id":
            assert table.c[column].nullable == (nullable == "YES"), column
    assert models.InventoryFermentable.__table__.c.stage.nullable is True


@needs_postgres
def test_upgrade_adds_the_table_and_the_column_and_touches_nothing_else(seeded):
    tables_before = _tables(seeded)
    columns_before = {
        table: _columns(seeded, table) for table in UNTOUCHED + (FERMENTABLES,)
    }
    before = _snapshot(seeded)
    assert STEPS not in tables_before
    assert STAGE not in columns_before[FERMENTABLES]
    assert before[FERMENTABLES][1] == 4
    assert before["batches"][1] == 2
    assert before["batch_tasks"][1] == 2

    _alembic(seeded, "upgrade", REVISION)

    assert _tables(seeded) == tables_before | {STEPS}
    columns = _columns(seeded, STEPS)
    assert set(columns) == set(STEP_COLUMNS)
    for name, (data_type, nullable, has_default) in STEP_COLUMNS.items():
        assert columns[name][:2] == (data_type, nullable), name
        assert (columns[name][2] is not None) == has_default, name
    assert _ids(seeded, STEPS) == []

    after = _columns(seeded, FERMENTABLES)
    assert after.pop(STAGE) == ("character varying", "YES", None)
    assert after == columns_before[FERMENTABLES]
    with seeded.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM inventory_fermentables WHERE stage IS NOT NULL")
        ).scalar() == 0
        # The recipe rows had the column all along and keep what it says.
        assert conn.execute(
            text("SELECT stage FROM recipe_fermentables")
        ).scalars().all() == ["fermentation"]
    for table in UNTOUCHED:
        assert _columns(seeded, table) == columns_before[table]
    assert _snapshot(seeded) == before


@needs_postgres
def test_the_table_has_its_keys_and_indexes_and_no_other_constraint(seeded):
    _alembic(seeded, "upgrade", REVISION)

    foreign = sorted(_constraints(seeded, STEPS, "f").values())
    assert foreign == [
        "FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE",
        "FOREIGN KEY (task_id) REFERENCES batch_tasks(id) ON DELETE SET NULL",
    ]
    assert list(_constraints(seeded, STEPS, "p").values()) == ["PRIMARY KEY (id)"]
    # Deliberately neither: a step may be recorded twice one day, and which
    # steps exist is the application's data.
    assert _constraints(seeded, STEPS, "u") == {}
    assert _constraints(seeded, STEPS, "c") == {}
    indexes = {
        index["name"]: (index["column_names"], bool(index["unique"]))
        for index in inspect(seeded).get_indexes(STEPS)
    }
    assert indexes == {name: (columns, False) for name, columns in STEP_INDEXES.items()}


@needs_postgres
def test_a_record_needs_a_batch_a_key_and_a_time_and_gets_its_stamps(seeded):
    _alembic(seeded, "upgrade", REVISION)
    batch = _ids(seeded, "batches")[0]

    with seeded.begin() as conn:
        first = _record(conn, batch, "treat_must")
        # Twice the same step: allowed by the table.
        second = _record(conn, batch, "treat_must", done_at="2026-12-22T09:00:00+00:00")
        # A key no drink has today: the table does not hold it to a list.
        _record(conn, batch, "rack_to_secondary")
    assert first != second
    with seeded.connect() as conn:
        stamps = conn.execute(
            text("SELECT created_at, updated_at, done_at FROM batch_steps WHERE id = :i"),
            {"i": first},
        ).one()
    assert stamps.created_at is not None and stamps.updated_at is not None
    assert stamps.done_at.utcoffset() is not None

    for statement in (
        "INSERT INTO batch_steps (step_key, done_at) VALUES ('pitch', now())",
        "INSERT INTO batch_steps (batch_id, done_at) VALUES (%d, now())" % batch,
        "INSERT INTO batch_steps (batch_id, step_key) VALUES (%d, 'pitch')" % batch,
        "INSERT INTO batch_steps (batch_id, step_key, done_at) VALUES (999999, 'pitch', now())",
        "INSERT INTO batch_steps (batch_id, step_key, done_at, task_id) "
        "VALUES (%d, 'pitch', now(), 999999)" % batch,
        "INSERT INTO batch_steps (batch_id, step_key, done_at) "
        "VALUES (%d, '%s', now())" % (batch, "k" * 33),
    ):
        with pytest.raises(Exception) as refused:
            with seeded.begin() as conn:
                conn.execute(text(statement))
        assert refused.type.__name__ in ("IntegrityError", "DataError"), statement
    assert len(_ids(seeded, STEPS)) == 3


@needs_postgres
def test_deleting_a_batch_deletes_its_records_and_only_its(seeded):
    _alembic(seeded, "upgrade", REVISION)
    first, second = _ids(seeded, "batches")
    with seeded.begin() as conn:
        _record(conn, first, "prepare_must")
        _record(conn, first, "treat_must")
        kept = _record(conn, second, "prepare_must")
        # What else hangs off the batch is cleared the way the application
        # clears it; this is about the step records alone.
        for table in ("inventory_fermentables", "batch_tasks"):
            conn.execute(text("DELETE FROM %s WHERE batch_id = :b" % table), {"b": first})

    with seeded.begin() as conn:
        conn.execute(text("DELETE FROM batches WHERE id = :b"), {"b": first})

    assert _ids(seeded, STEPS) == [kept]
    assert _ids(seeded, "batches") == [second]


@needs_postgres
def test_deleting_the_task_of_a_wait_leaves_the_record_and_clears_its_link(seeded):
    _alembic(seeded, "upgrade", REVISION)
    batch = _ids(seeded, "batches")[0]
    with seeded.begin() as conn:
        task = conn.execute(
            text(
                "INSERT INTO batch_tasks (batch_id, title, is_milestone, sort_order) "
                "VALUES (:b, 'Campden wait over: pitch the yeast', false, 0) RETURNING id"
            ),
            {"b": batch},
        ).scalar()
        step = _record(conn, batch, "treat_must", task_id=task)
    before = _checksum(seeded, STEPS, minus=("task_id",))

    with seeded.begin() as conn:
        conn.execute(text("DELETE FROM batch_tasks WHERE id = :t"), {"t": task})

    with seeded.connect() as conn:
        assert conn.execute(
            text("SELECT task_id FROM batch_steps WHERE id = :s"), {"s": step}
        ).one() == (None,)
    assert _checksum(seeded, STEPS, minus=("task_id",)) == before
    # The link to the batch, unlike the one to the task, cannot be cleared.
    with pytest.raises(IntegrityError):
        with seeded.begin() as conn:
            conn.execute(text("UPDATE batch_steps SET batch_id = NULL"))


@needs_postgres
def test_a_second_upgrade_is_harmless_and_keeps_what_was_recorded(seeded):
    _alembic(seeded, "upgrade", REVISION)
    batch = _ids(seeded, "batches")[0]
    with seeded.begin() as conn:
        _record(conn, batch, "treat_must")
        conn.execute(
            text("UPDATE inventory_fermentables SET stage = 'fermentation' WHERE name = 'Table sugar'")
        )
    steps = _checksum(seeded, STEPS)
    rows = _checksum(seeded, FERMENTABLES)
    columns = {table: _columns(seeded, table) for table in (STEPS, FERMENTABLES)}

    _alembic(seeded, "upgrade", REVISION)
    # And with the version table wound back, so the upgrade really runs again.
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :p"), {"p": PREVIOUS})
    _alembic(seeded, "upgrade", REVISION)

    assert _checksum(seeded, STEPS) == steps
    assert _checksum(seeded, FERMENTABLES) == rows
    assert {table: _columns(seeded, table) for table in (STEPS, FERMENTABLES)} == columns
    assert set(STEP_INDEXES) == {
        index["name"] for index in inspect(seeded).get_indexes(STEPS)
    }


@needs_postgres
def test_a_missing_index_is_put_back_by_a_re_run(seeded):
    """Half an upgrade (a table made by hand, or by ``create_all``) is finished."""
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text("DROP INDEX ix_batch_steps_batch_step"))
        conn.execute(text("UPDATE alembic_version SET version_num = :p"), {"p": PREVIOUS})

    _alembic(seeded, "upgrade", REVISION)

    assert set(STEP_INDEXES) == {
        index["name"] for index in inspect(seeded).get_indexes(STEPS)
    }


@needs_postgres
def test_the_downgrade_removes_exactly_what_was_added(seeded):
    tables_before = _tables(seeded)
    columns_before = {
        table: _columns(seeded, table) for table in UNTOUCHED + (FERMENTABLES,)
    }
    before = _snapshot(seeded)
    _alembic(seeded, "upgrade", REVISION)
    batch = _ids(seeded, "batches")[0]
    with seeded.begin() as conn:
        task = conn.execute(
            text(
                "INSERT INTO batch_tasks (batch_id, title, is_milestone, sort_order) "
                "VALUES (:b, 'Campden wait over: pitch the yeast', false, 0) RETURNING id"
            ),
            {"b": batch},
        ).scalar()
        _record(conn, batch, "treat_must", task_id=task)
        conn.execute(
            text("UPDATE inventory_fermentables SET stage = 'fermentation' WHERE name = 'Table sugar'")
        )
    with_task = _snapshot(seeded)
    assert with_task["batch_tasks"][1] == 3

    _alembic(seeded, "downgrade", PREVIOUS)

    assert _tables(seeded) == tables_before
    for table in UNTOUCHED + (FERMENTABLES,):
        assert _columns(seeded, table) == columns_before[table]
    # The task the step pointed at is a task like any other and stays.
    assert _checksum(seeded, "batch_tasks") == with_task["batch_tasks"]
    assert _checksum(seeded, "batches") == before["batches"]
    assert _checksum(seeded, "recipe_fermentables") == before["recipe_fermentables"]
    assert _checksum(seeded, FERMENTABLES) == before[FERMENTABLES]

    _alembic(seeded, "upgrade", REVISION)
    assert _tables(seeded) == tables_before | {STEPS}
    assert _ids(seeded, STEPS) == []
    assert STAGE in _columns(seeded, FERMENTABLES)
    assert _checksum(seeded, FERMENTABLES, minus=(STAGE,)) == before[FERMENTABLES]
    with seeded.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM inventory_fermentables WHERE stage IS NOT NULL")
        ).scalar() == 0


@needs_postgres
def test_a_second_downgrade_is_harmless(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})

    _alembic(seeded, "downgrade", PREVIOUS)

    assert STEPS not in _tables(seeded)
    assert STAGE not in _columns(seeded, FERMENTABLES)


@needs_postgres
def test_the_chain_from_empty_ends_with_the_table_and_the_column(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    assert set(_columns(pg_engine, STEPS)) == set(STEP_COLUMNS)
    assert STAGE in _columns(pg_engine, FERMENTABLES)
    assert set(STEP_INDEXES) == {
        index["name"] for index in inspect(pg_engine).get_indexes(STEPS)
    }
