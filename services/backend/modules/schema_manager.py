"""Startup schema management: Alembic is the only source of truth (#115, #219).

History, because the shape of this module only makes sense with it. The app used
to create its schema at startup with ``Base.metadata.create_all`` plus a
hand-written "column bridge" of ``ALTER TABLE ... ADD COLUMN IF NOT EXISTS``
statements, because Alembic migrations never ran on deploy. #115 made Alembic
the intended source of truth but kept three band-aids: a ``stamp`` that adopted
any create_all database without verifying anything, a ``create_all`` reconcile
after every start, and a ``create_all`` fallback whenever a migration failed.
The result was a live schema 124 structural differences away from what the
migration chain builds, with ``alembic_version`` claiming ``0029`` while the
schema sat at the ``0039`` level (#219).

What this module does now, on PostgreSQL:

1. ``_refuse_unversioned_populated_db`` - a database with application tables and
   no ``alembic_version`` is refused by name, because guessing which revision
   built it is precisely what caused #219.
2. ``alembic upgrade head`` - no ``try``/``except``. A failed migration makes
   the process exit; see ``ensure_schema``.
3. ``log_drift_if_any`` - reports model/schema drift, never mutates. The hard
   gate is ``alembic check`` in CI.

Gone with #219 T2: ``create_all`` on PostgreSQL, ``sync_missing_columns``, the
``create_all_fallback`` path, the ``SCHEMA_STRICT`` escape hatch (strict is now
the only behaviour, so the flag had nothing left to select) and the unverified
``stamp``-on-any-legacy-database branch.

Gone with #219 T3: ``adopt_legacy_create_all_db`` and everything that served it
(the ``0029`` pin, condition C2's pinned post-baseline revision set, and
``HOPPYBREW_SEED_CATALOG_ON_ADOPT``, which was decision D1). It ran once, on
2026-10-21, on the one create_all-managed database that existed; live records
``0042_seed_catalog`` on the baselined chain and no other database on any host
was ever adoptable. Keeping a startup branch that stamps a revision on a
database it has only inspected is a loaded gun with no remaining target, so it
is deleted rather than left dormant. ``tests/test_modules/test_schema_manager.py``
asserts it stays deleted.

SQLite (the test suite and local dev) still uses ``create_all``. That is safe
for a specific reason: ``0040_baseline`` was generated from the same
``Base.metadata`` that ``create_all`` uses, and the two were measured to produce
byte-identical PostgreSQL schemas, so the test path and the deploy path are two
renderings of one declaration rather than two sources of truth.
"""

from __future__ import annotations

import logging

from logger_config import get_logger
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect

logger = get_logger(__name__)

_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# The generated baseline (T1): the base of the only chain that exists, and the
# revision a database would have to be stamped at by hand if someone ever
# insisted on versioning a create_all database instead of rebuilding it.
BASELINE_REVISION = "0040_baseline"

# How much of an autogenerate diff goes into one log line.
_DIFF_LOG_LIMIT = 4000


class UnversionedDatabaseError(RuntimeError):
    """A PostgreSQL database has application tables but no ``alembic_version``.

    Raised rather than worked around: it propagates out of the lifespan, uvicorn
    fails to start and the container stays red. The failure mode that replaces
    is worse than an outage - the pre-#219 code stamped ``head`` on any database
    in this state, which is how the live schema came to be 124 structural
    differences away from what its recorded revision claimed.
    """


def _alembic_config(connection=None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    if connection is not None:
        # env.py reuses this live connection instead of opening its own engine.
        cfg.attributes["connection"] = connection
    return cfg


def _flatten_diff(diff) -> list:
    flat = []
    for entry in diff:
        if isinstance(entry, list):
            flat.extend(_flatten_diff(entry))
        else:
            flat.append(entry)
    return flat


def _describe_diff(diff) -> str:
    """Render an autogenerate diff the way ``alembic check`` renders it."""
    operations = _flatten_diff(diff)
    rendered = repr(diff)
    if len(rendered) > _DIFF_LOG_LIMIT:
        rendered = f"{rendered[:_DIFF_LOG_LIMIT]}... [{len(rendered)} chars]"
    return f"{len(operations)} operation(s): {rendered}"


def schema_diff(connection) -> list:
    """Autogenerate comparison of the live schema against ``Base.metadata``.

    Configured exactly like ``migrations/env.py`` (``compare_type=True``,
    ``compare_server_default`` left off) so this and the ``alembic check`` gate
    in CI answer the same question. Server defaults are deliberately not
    compared: 25 of the 124 differences #219 catalogued were ``now()`` versus
    ``CURRENT_TIMESTAMP`` for the same function, and gating on that rendering
    noise would make the comparison untrustworthy.
    """
    from database import Base
    import Database.Models  # noqa: F401 - register every table on Base

    context = MigrationContext.configure(
        connection,
        opts={"compare_type": True, "target_metadata": Base.metadata},
    )
    # Alembic's PostgreSQL dialect logs one INFO line per autoincrement column
    # it inspects ("Detected sequence named 'x_id_seq' as owned by integer
    # column 'x(id)', assuming SERIAL and omitting"). On live that is 49 lines
    # of nothing on every single start, which trains the reader to skip the
    # startup log -- where the migration result also lives. Quieted for the
    # duration of the comparison only, and only to WARNING, so a real problem
    # from that logger still prints.
    ddl_logger = logging.getLogger("alembic.ddl.postgresql")
    previous_level = ddl_logger.level
    ddl_logger.setLevel(logging.WARNING)
    try:
        return compare_metadata(context, Base.metadata)
    finally:
        ddl_logger.setLevel(previous_level)


def _refuse_unversioned_populated_db(engine) -> None:
    """Refuse a populated PostgreSQL database that Alembic has never recorded.

    ``upgrade head`` would start at ``0040_baseline``, whose ``CREATE TABLE``
    statements fail against existing tables - loud, but with a message
    (``relation "recipes" already exists``) that reads like a bug in the
    migration rather than a statement about the database. So the condition is
    named here, once, before anything runs.

    This is the slot the #219 band-aid occupied, and the contrast is the point:
    that branch stamped ``head`` on exactly this database and verified nothing.
    Refusing is the only safe answer, because the version a database "should"
    have is not observable from its tables - two schemas can look alike and
    have been built by different chains.
    """
    inspector = inspect(engine)
    if inspector.has_table("alembic_version"):
        return
    tables = sorted(t for t in inspector.get_table_names() if t != "alembic_version")
    if not tables:
        return
    raise UnversionedDatabaseError(
        "Refusing to migrate: this database has "
        f"{len(tables)} application table(s) (e.g. {', '.join(tables[:3])}) but "
        "no alembic_version, so nothing records which revision built it. "
        "Guessing is what #219 exists to undo, and migrating would fail "
        "halfway through creating tables that already exist. Either point the "
        "app at an empty database and let the chain build it, or - only after "
        "proving the schema matches with 'alembic check' - stamp it "
        f"deliberately by hand ('alembic stamp {BASELINE_REVISION}')."
    )


def log_drift_if_any(engine) -> list:
    """Report model/schema drift after migrating. Never mutates, never aborts.

    Keeps the *purpose* of the old ``sync_missing_columns`` - notice drift early
    - without its behaviour of writing DDL at runtime. It does not abort either:
    a cosmetic diff must not be able to take live down. The hard gate is
    ``alembic check`` on every PR.

    Returns the diff, so tests and callers can assert on it without re-running
    the comparison.
    """
    with engine.connect() as connection:
        diff = schema_diff(connection)
    if diff:
        logger.error(
            "Schema drift after migrating: the database does not match the "
            "models. Generate a revision (alembic revision --autogenerate); "
            "nothing was changed here. %s",
            _describe_diff(diff),
        )
    return diff


def ensure_schema(engine) -> str:
    """Bring the database schema up to date and return the action taken.

    **There is no fallback.** If a migration fails the exception propagates, the
    lifespan raises, uvicorn fails to start and the container is unhealthy. That
    is the deliberate trade (#219): a short outage is recoverable by rolling the
    image back, whereas a silent ``create_all`` serves a schema nobody declared
    and poisons every migration after it.
    """
    from database import Base
    import Database.Models  # noqa: F401 - register every table on Base

    dialect = engine.dialect.name

    if dialect == "sqlite":
        Base.metadata.create_all(bind=engine, checkfirst=True)
        logger.info("Schema ready via create_all (dialect=%s)", dialect)
        return "create_all"

    _refuse_unversioned_populated_db(engine)

    logger.info("Applying Alembic migrations: upgrade head")
    with engine.begin() as connection:
        command.upgrade(_alembic_config(connection), "head")

    log_drift_if_any(engine)
    logger.info("Schema ready via Alembic (upgrade)")
    return "upgrade"
