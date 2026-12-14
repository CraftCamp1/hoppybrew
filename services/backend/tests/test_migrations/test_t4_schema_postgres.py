"""What #219 T4 does to a PostgreSQL schema, and what it does to live's rows.

These need PostgreSQL, for reasons that are the point rather than an
inconvenience: ``ALTER COLUMN TYPE``, FK ``ON DELETE`` rebuilds and partial
unique indexes do not exist on SQLite, and #296's history is a reminder that a
migration SQLite "passes" can still be wrong (the VARCHAR(32) landmine). They
skip without a server and run in the ``migrations`` job of
``.github/workflows/pr-validation.yml``, which already has a
``postgres:16-alpine`` service.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t4_schema_postgres.py

Each test gets its own throwaway database, created and dropped here.

Issues: #220, #221, #223, #224, #225, #227, #384, #385, #386.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError

from modules.schema_manager import ensure_schema

from .chain import chain_head

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #219 T4 "
    "schema tests",
)

# Wherever the chain ends today, not a literal: these tests assert "startup
# reaches the head", and pinning T4's own head here broke them the moment
# the device-ingest release added revisions after it.
CHAIN_HEAD = chain_head()
# What release 3 recorded. The rollback target, and the revision every T4
# downgrade has to land back on.
RELEASE_3_HEAD = "0042_seed_catalog"

# Every table carrying an ``inventory`` column, and the type it had before T4.
INVENTORY_BEFORE = {
    "recipe_hops": "character varying",
    "inventory_hops": "character varying",
    "recipe_yeasts": "character varying",
    "recipe_miscs": "character varying",
    "recipe_fermentables": "character varying",
    "inventory_miscs": "integer",
    "water": "integer",
    "inventory_fermentables": "double precision",
}

WIDENED = [
    ("equipment", "tun_volume"),
    ("equipment", "tun_weight"),
    ("equipment", "tun_specific_heat"),
    ("equipment", "top_up_water"),
    ("equipment", "trub_chiller_loss"),
    ("equipment", "evap_rate"),
    ("equipment", "lauter_deadspace"),
    ("equipment", "top_up_kettle"),
    ("equipment", "hop_utilization"),
    ("mash", "grain_temp"),
    ("mash", "tun_temp"),
    ("mash", "sparge_temp"),
    ("mash", "tun_weight"),
    ("mash", "tun_specific_heat"),
    ("mash_step", "infuse_amount"),
    ("mash_step", "step_temp"),
    ("mash_step", "end_temp"),
    ("mash_step", "infuse_temp"),
]

FK_INDEXES = [
    "ix_recipe_hops_recipe_id",
    "ix_recipe_fermentables_recipe_id",
    "ix_recipe_yeasts_recipe_id",
    "ix_recipe_miscs_recipe_id",
    "ix_batches_equipment_id",
    "ix_batches_source_water_profile_id",
    "ix_batches_target_water_profile_id",
    "ix_batches_fermentation_profile_id",
    "ix_water_recipe_id",
]

# PostgreSQL's pg_constraint.confdeltype codes.
NO_ACTION = "a"
SET_NULL = "n"
CASCADE = "c"

DELETE_ACTIONS = {
    "batches_equipment_id_fkey": SET_NULL,
    "ingredient_substitute_entries_supplier_product_id_fkey": SET_NULL,
    "ingredient_substitute_entries_library_fermentable_id_fkey": SET_NULL,
    "ingredient_substitute_entries_library_hop_id_fkey": SET_NULL,
    "ingredient_substitute_entries_library_yeast_id_fkey": SET_NULL,
    "ingredient_substitute_entries_library_misc_id_fkey": SET_NULL,
    "recipe_versions_recipe_id_fkey": CASCADE,
}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t4_%s" % uuid.uuid4().hex[:10]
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
def at_release_3(pg_engine):
    """A database built up to release 3's head and no further.

    This is the shape live was in before this release, so it is what every
    "what does T4 do to live" assertion below starts from.
    """
    _alembic(pg_engine, "upgrade", RELEASE_3_HEAD)
    assert _version(pg_engine) == RELEASE_3_HEAD
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``.

    The connection is injected through ``config.attributes`` exactly as
    ``modules.schema_manager`` does it, because the root ``conftest.py`` forces
    ``DATABASE_URL`` to SQLite before anything imports - so a config that
    resolves its own URL would quietly migrate the wrong database.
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
        return conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar()


def _column_type(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).scalar()


def _indexes(engine):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
            )
        }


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


# --------------------------------------------------------------------------
# #221 - the inventory columns
# --------------------------------------------------------------------------


def test_release_3_still_has_the_drifted_inventory_types(at_release_3):
    """The starting point, asserted so the next test means something."""
    for table, expected in INVENTORY_BEFORE.items():
        assert _column_type(at_release_3, table, "inventory") == expected


def test_every_inventory_column_ends_up_double_precision(at_release_3):
    ensure_schema(at_release_3)
    assert _version(at_release_3) == CHAIN_HEAD
    for table in INVENTORY_BEFORE:
        assert _column_type(at_release_3, table, "inventory") == "double precision"


def test_well_formed_text_quantities_keep_their_value(at_release_3):
    """The cast is lossless for anything that was actually a number.

    These are the shapes live's 525 non-null text values are in - plain
    integers, decimals and negatives - plus the unit-bearing and junk forms the
    defensive cast exists for.
    """
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO recipe_hops (id, name, inventory) VALUES "
                "(9001, 'plain', '50'), (9002, 'decimal', '18.09'), "
                "(9003, 'negative', '-39.2'), (9004, 'zero', '0'), "
                "(9005, 'null', NULL)"
            )
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        rows = dict(
            conn.execute(
                text(
                    "SELECT name, inventory FROM recipe_hops "
                    "WHERE id BETWEEN 9001 AND 9005"
                )
            ).fetchall()
        )
    assert rows == {
        "plain": 50.0,
        "decimal": 18.09,
        "negative": -39.2,
        "zero": 0.0,
        "null": None,
    }


def test_unparseable_text_becomes_null_instead_of_aborting(at_release_3):
    """The defensive cast: junk must not take the whole migration down.

    Live had none of these - 0 of 525 values would be nulled, measured on a
    copy before shipping - but another install might, and a failed ALTER would
    stop the app from starting.
    """
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO recipe_hops (id, name, inventory) VALUES "
                "(9101, 'units', '4.5 kg'), (9102, 'words', 'n/a'), "
                "(9103, 'empty', ''), (9104, 'two dots', '1.2.3')"
            )
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        rows = dict(
            conn.execute(
                text(
                    "SELECT name, inventory FROM recipe_hops "
                    "WHERE id BETWEEN 9101 AND 9104"
                )
            ).fetchall()
        )
    # The number is salvaged out of a unit-bearing value; genuine junk is NULL.
    assert rows == {
        "units": 4.5,
        "words": None,
        "empty": None,
        "two dots": None,
    }


# --------------------------------------------------------------------------
# #220 - the widened profile numerics
# --------------------------------------------------------------------------


def test_the_profile_numerics_are_widened(at_release_3):
    for table, column in WIDENED:
        assert _column_type(at_release_3, table, column) == "integer"

    ensure_schema(at_release_3)

    for table, column in WIDENED:
        assert _column_type(at_release_3, table, column) == "double precision"


# `equipment.boil_size` and `equipment.batch_size` were the first two entries
# in WIDENED. #220 widened them; #451 removed them entirely, because they were
# copies of the recipe's own numbers and copying them is what made live hold
# 40 `equipment` rows for 5 pots. Both facts are still worth recording: the
# widening happened, and then the columns stopped existing.
LATER_DROPPED = [
    ("equipment", "boil_size"),
    ("equipment", "batch_size"),
    ("equipment", "boil_time"),
]


def test_the_columns_that_described_a_recipe_are_gone_by_head(at_release_3):
    for table, column in LATER_DROPPED:
        assert _column_type(at_release_3, table, column) is not None, (
            "%s.%s should exist at release 3" % (table, column)
        )

    ensure_schema(at_release_3)

    for table, column in LATER_DROPPED:
        assert _column_type(at_release_3, table, column) is None, (
            "%s.%s survived #451" % (table, column)
        )
    # The recipe keeps its own, which is the whole point.
    assert _column_type(at_release_3, "recipes", "batch_size") == "double precision"
    assert _column_type(at_release_3, "equipment", "max_volume") == "double precision"


def test_widening_preserves_the_existing_whole_numbers(at_release_3):
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO mash (id, name, grain_temp, tun_temp, tun_weight) "
                "VALUES (9201, 'Widen me', 22, 20, 8)"
            )
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        row = conn.execute(
            text(
                "SELECT grain_temp, tun_temp, tun_weight FROM mash WHERE id = 9201"
            )
        ).fetchone()
    assert row == (22.0, 20.0, 8.0)


def test_a_fraction_can_be_stored_after_the_widening(at_release_3):
    """The bug #220 is about: 0.12 used to land as 0 and 8.5 as 8."""
    ensure_schema(at_release_3)
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO mash (id, name, tun_specific_heat, tun_weight) "
                "VALUES (9202, 'Fractional', 0.12, 8.5)"
            )
        )
    with at_release_3.connect() as conn:
        row = conn.execute(
            text(
                "SELECT tun_specific_heat, tun_weight FROM mash WHERE id = 9202"
            )
        ).fetchone()
    assert row == (0.12, 8.5)


# --------------------------------------------------------------------------
# #225 - the FK indexes
# --------------------------------------------------------------------------


def test_the_fk_indexes_are_created(at_release_3):
    before = _indexes(at_release_3)
    assert not (before & set(FK_INDEXES))

    ensure_schema(at_release_3)

    assert set(FK_INDEXES) <= _indexes(at_release_3)


# --------------------------------------------------------------------------
# #227 - the batches.status CHECK
# --------------------------------------------------------------------------


def test_the_status_check_is_created_and_enforced(at_release_3):
    assert "ck_batches_status" not in _constraint_names(at_release_3)

    ensure_schema(at_release_3)

    assert "ck_batches_status" in _constraint_names(at_release_3)

    recipe_id = _a_recipe(at_release_3)
    with pytest.raises((IntegrityError, DBAPIError)):
        with at_release_3.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO batches (batch_name, batch_number, batch_size, "
                    "status, brewer, brew_date, recipe_id) VALUES "
                    "('Bad status', 1, 20, 'not-a-status', 'me', now(), :r)"
                ),
                {"r": recipe_id},
            )


def test_case_and_whitespace_drift_is_absorbed(at_release_3):
    """The one UPDATE this migration is allowed to make, and only where needed.

    Live's 34 batches were already clean - 0 rows match the WHERE - so on live
    the normalisation touches nothing. A database that drifted gets fixed
    rather than refused.
    """
    recipe_id = _a_recipe(at_release_3)
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, recipe_id) VALUES "
                "(9301, 'Drifted', 1, 20, '  Fermenting ', 'me', now(), :r), "
                "(9302, 'Clean', 2, 20, 'archived', 'me', now(), :r)"
            ),
            {"r": recipe_id},
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        rows = dict(
            conn.execute(
                text("SELECT id, status FROM batches WHERE id IN (9301, 9302)")
            ).fetchall()
        )
    assert rows == {9301: "fermenting", 9302: "archived"}


def test_a_status_outside_the_enum_stops_the_migration(at_release_3):
    """Loudly, with the offending value, rather than guessing. Issue #227."""
    recipe_id = _a_recipe(at_release_3)
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO batches (batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, recipe_id) VALUES "
                "('Unknown', 1, 20, 'half-brewed', 'me', now(), :r)"
            ),
            {"r": recipe_id},
        )

    with pytest.raises(Exception) as excinfo:
        ensure_schema(at_release_3)
    assert "half-brewed" in str(excinfo.value)
    # The whole ``upgrade head`` runs in one PostgreSQL transaction, so a
    # failure anywhere in the chain rolls the lot back and the database is left
    # exactly where it started. That is the property the go-live checklist
    # leans on: a refused migration needs no rollback of its own, only the
    # previous image.
    assert _version(at_release_3) == RELEASE_3_HEAD
    assert "ck_batches_status" not in _constraint_names(at_release_3)
    assert not (set(FK_INDEXES) & _indexes(at_release_3))
    assert _column_type(at_release_3, "recipe_hops", "inventory") == (
        "character varying"
    )


# --------------------------------------------------------------------------
# #224 - the profile name uniques
# --------------------------------------------------------------------------


def test_the_profile_name_uniques_are_created(at_release_3):
    names = {"uq_mash_name", "uq_fermentation_profiles_name"}
    assert not (names & _constraint_names(at_release_3))

    ensure_schema(at_release_3)

    assert names <= _constraint_names(at_release_3)


def test_duplicate_profile_names_stop_the_migration(at_release_3):
    """It refuses rather than merging or renaming. Issues #224 and F2.

    #296's version of this migration deleted value-identical profiles and
    re-pointed batches at a survivor, with the name left out of its comparison
    - so two profiles a user had deliberately named differently and filled
    identically were merged into one. That is the startup behaviour T3 removed;
    it does not come back as a migration.
    """
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO mash (id, name, notes) VALUES "
                "(9401, 'Single Infusion', 'mine'), "
                "(9402, 'Single Infusion', 'also mine')"
            )
        )

    with pytest.raises(Exception) as excinfo:
        ensure_schema(at_release_3)
    assert "Single Infusion" in str(excinfo.value)

    # Both rows are still there. Nothing was merged, renamed or deleted.
    with at_release_3.connect() as conn:
        rows = conn.execute(
            text("SELECT id, name, notes FROM mash WHERE id IN (9401, 9402) "
                 "ORDER BY id")
        ).fetchall()
    assert rows == [
        (9401, "Single Infusion", "mine"),
        (9402, "Single Infusion", "also mine"),
    ]


def test_value_identical_profiles_with_different_names_are_left_alone(
    at_release_3,
):
    """The case #296's merge would have silently collapsed. Issue #224 / F2."""
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO mash (id, name, notes) VALUES "
                "(9411, 'Weekday mash', NULL), (9412, 'Weekend mash', NULL)"
            )
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        names = [
            row[0]
            for row in conn.execute(
                text("SELECT name FROM mash WHERE id IN (9411, 9412) ORDER BY id")
            )
        ]
    assert names == ["Weekday mash", "Weekend mash"]


# --------------------------------------------------------------------------
# #223 / #385 - the ON DELETE actions
# --------------------------------------------------------------------------


def test_the_delete_actions_are_applied(at_release_3):
    for constraint in DELETE_ACTIONS:
        assert _delete_action(at_release_3, constraint) == NO_ACTION

    ensure_schema(at_release_3)

    for constraint, expected in DELETE_ACTIONS.items():
        assert _delete_action(at_release_3, constraint) == expected


def test_deleting_a_recipe_with_versions_now_works(at_release_3):
    """recipe_versions.recipe_id CASCADE. Issue #385.

    ``recipe_versions`` is empty on live, so there is no impact today. Once it
    has rows, this delete fails with an FK error without the CASCADE - which is
    the whole reason to adopt the action now rather than after the first bug
    report.
    """
    ensure_schema(at_release_3)
    recipe_id = _a_recipe(at_release_3)
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO recipe_versions (recipe_id, version_number) "
                "VALUES (:r, 1)"
            ),
            {"r": recipe_id},
        )

    with at_release_3.begin() as conn:
        conn.execute(text("DELETE FROM recipes WHERE id = :r"), {"r": recipe_id})

    with at_release_3.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM recipe_versions WHERE recipe_id = :r"),
                {"r": recipe_id},
            ).scalar()
            == 0
        )


# --------------------------------------------------------------------------
# #384 - the supplier-product partial uniques
# --------------------------------------------------------------------------


def test_the_partial_uniques_are_created_with_their_predicates(at_release_3):
    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        definitions = dict(
            conn.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE tablename = 'supplier_products' "
                    "AND indexname IN ('uq_sp_sid_extid', 'uq_sp_sid_url_noext')"
                )
            ).fetchall()
        )

    assert set(definitions) == {"uq_sp_sid_extid", "uq_sp_sid_url_noext"}
    extid = definitions["uq_sp_sid_extid"]
    assert "UNIQUE INDEX" in extid
    assert "(supplier_id, external_product_id)" in extid
    assert "WHERE (external_product_id IS NOT NULL)" in extid
    url = definitions["uq_sp_sid_url_noext"]
    assert "UNIQUE INDEX" in url
    assert "(supplier_id, product_url)" in url
    assert "WHERE (external_product_id IS NULL)" in url


def test_the_url_rule_binds_only_without_an_external_id(at_release_3):
    """The rule is partial, and both halves of it bite. Issue #384.

    Written through the ORM rather than raw SQL so the model's own defaults
    fill ``supplier_products``' several NOT NULL columns.
    """
    from sqlalchemy.orm import Session

    from Database.Models.Suppliers.supplier import SupplierProduct

    ensure_schema(at_release_3)
    supplier_id = _a_supplier(at_release_3)

    def _add(session, url, external_id=None, name="Malt"):
        session.add(
            SupplierProduct(
                supplier_id=supplier_id,
                product_url=url,
                external_product_id=external_id,
                name=name,
            )
        )
        session.commit()

    # No external id: one listing per URL.
    with Session(at_release_3) as session:
        _add(session, "http://example.com/malt")
        with pytest.raises((IntegrityError, DBAPIError)):
            _add(session, "http://example.com/malt", name="Malt again")
        session.rollback()

    # With external ids the URL rule does not apply, which is the reason it is
    # partial: one shop product page, several package sizes.
    with Session(at_release_3) as session:
        _add(session, "http://example.com/hops", "SKU-500G", "Hops 500 g")
        _add(session, "http://example.com/hops", "SKU-1KG", "Hops 1 kg")

    # But the same external id twice is still refused.
    with Session(at_release_3) as session:
        with pytest.raises((IntegrityError, DBAPIError)):
            _add(session, "http://example.com/other", "SKU-500G", "Dup")
        session.rollback()

    with at_release_3.connect() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM supplier_products "
                    "WHERE product_url = 'http://example.com/hops'"
                )
            ).scalar()
            == 2
        )


# --------------------------------------------------------------------------
# #224 - the endpoints above uq_fermentation_profiles_name, on PostgreSQL
# --------------------------------------------------------------------------
#
# The endpoint tests live in tests/test_endpoints/ and run on SQLite only:
# tests/conftest.py pins the shared engine to SQLite in-memory, and the CI job
# with a PostgreSQL service runs this directory rather than that one. So the
# PostgreSQL half of the net's error-text matching - the branch that actually
# runs on live - would otherwise never be executed by CI. These two cover it.
#
# They call the endpoint functions directly against a PostgreSQL session
# rather than going through TestClient, because the app's dependency override
# is pinned to SQLite for the whole test session.


def _fermentation_session(engine):
    from sqlalchemy.orm import Session

    return Session(engine)


def test_the_create_net_answers_409_on_postgresql(at_release_3, monkeypatch):
    """PostgreSQL names the index; the net has to recognise that wording.

    With the pre-check disabled - the only way to reach the net - the raw
    error is ``duplicate key value violates unique constraint
    "uq_fermentation_profiles_name"``, not SQLite's
    ``fermentation_profiles.name``.
    """
    import Database.Schemas.fermentation_profiles as schemas
    from fastapi import HTTPException

    from api.endpoints import fermentation_profiles as endpoint

    ensure_schema(at_release_3)

    with _fermentation_session(at_release_3) as session:
        # Called directly, so the signed-in user (#447) is passed explicitly:
        # None, which is what auth-off resolves to.
        endpoint.create_fermentation_profile(
            schemas.FermentationProfileCreate(name="Taken"), session, None
        )

        monkeypatch.setattr(
            endpoint, "_assert_name_available", lambda *args, **kwargs: None
        )

        with pytest.raises(HTTPException) as excinfo:
            endpoint.create_fermentation_profile(
                schemas.FermentationProfileCreate(name="Taken"), session, None
            )
        assert excinfo.value.status_code == 409
        assert excinfo.value.detail == (
            "Fermentation profile with name 'Taken' already exists"
        )


def test_the_update_net_answers_409_on_postgresql(at_release_3, monkeypatch):
    """The rename path, where the net first failed.

    It passed ``update_data.get("name", db_profile.name)`` into the handler;
    Python evaluates that default eagerly, so the ORM attribute was read while
    the session still held a failed flush and raised ``PendingRollbackError``
    instead of answering 409.
    """
    import Database.Schemas.fermentation_profiles as schemas
    from fastapi import HTTPException

    from api.endpoints import fermentation_profiles as endpoint

    ensure_schema(at_release_3)

    with _fermentation_session(at_release_3) as session:
        endpoint.create_fermentation_profile(
            schemas.FermentationProfileCreate(name="Taken"), session, None
        )
        mine = endpoint.create_fermentation_profile(
            schemas.FermentationProfileCreate(name="Mine"), session, None
        )
        mine_id = mine.id

        monkeypatch.setattr(
            endpoint, "_assert_name_available", lambda *args, **kwargs: None
        )

        with pytest.raises(HTTPException) as excinfo:
            endpoint.update_fermentation_profile(
                mine_id,
                schemas.FermentationProfileUpdate(name="Taken"),
                session,
            )
        assert excinfo.value.status_code == 409
        assert excinfo.value.detail == (
            "Fermentation profile with name 'Taken' already exists"
        )

        # The session recovered, so the rename was refused rather than leaving
        # the request half-done.
        session.rollback()
        still = endpoint.get_fermentation_profile(mine_id, session)
        assert still.name == "Mine"


# --------------------------------------------------------------------------
# #386 - the plaintext password column
# --------------------------------------------------------------------------


def test_the_password_column_is_dropped(at_release_3):
    assert _column_type(at_release_3, "user", "password") == "character varying"

    ensure_schema(at_release_3)

    assert _column_type(at_release_3, "user", "password") is None
    assert _column_type(at_release_3, "user", "hashed_password") == (
        "character varying"
    )


def test_an_existing_user_survives_the_drop(at_release_3):
    """Live's one user has a hashed_password and a NULL password. Issue #386."""
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO \"user\" (username, email, hashed_password, role, "
                "is_active, is_verified) VALUES "
                "('keeper', 'keeper@example.com', 'hash-goes-here', 'admin', "
                "true, true)"
            )
        )

    ensure_schema(at_release_3)

    with at_release_3.connect() as conn:
        row = conn.execute(
            text(
                "SELECT username, hashed_password FROM \"user\" "
                "WHERE username = 'keeper'"
            )
        ).fetchone()
    assert row == ("keeper", "hash-goes-here")


# --------------------------------------------------------------------------
# the rollback
# --------------------------------------------------------------------------


def test_the_downgrade_puts_release_3s_schema_back(at_release_3):
    """The go-live rollback, in the order the checklist gives it.

    The release-4 image downgrades to ``0042_seed_catalog`` **before** the
    image is switched back, because release 3's chain cannot locate any
    revision past ``0042`` and refuses to start.
    """
    ensure_schema(at_release_3)
    assert _version(at_release_3) == CHAIN_HEAD

    _alembic(at_release_3, "downgrade", RELEASE_3_HEAD)

    assert _version(at_release_3) == RELEASE_3_HEAD
    for table, expected in INVENTORY_BEFORE.items():
        assert _column_type(at_release_3, table, "inventory") == expected
    for table, column in WIDENED:
        assert _column_type(at_release_3, table, column) == "integer"
    assert _column_type(at_release_3, "user", "password") == "character varying"
    assert not (set(FK_INDEXES) & _indexes(at_release_3))
    assert not (
        {"ck_batches_status", "uq_mash_name", "uq_fermentation_profiles_name"}
        & _constraint_names(at_release_3)
    )
    assert not (
        {"uq_sp_sid_extid", "uq_sp_sid_url_noext"} & _indexes(at_release_3)
    )
    for constraint in DELETE_ACTIONS:
        assert _delete_action(at_release_3, constraint) == NO_ACTION


def test_the_round_trip_keeps_well_formed_quantities(at_release_3):
    """Upgrade, roll back, and the text values come back as they were.

    True because every value live stores is already canonical numeric text;
    a value like '4.5 kg' would come back as '4.5', which is why the report
    says the pre-deploy dump is the real rollback for a database that has junk
    in those columns.
    """
    with at_release_3.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO recipe_hops (id, name, inventory) VALUES "
                "(9501, 'plain', '50'), (9502, 'decimal', '18.09'), "
                "(9503, 'negative', '-39.2'), (9504, 'zero', '0')"
            )
        )

    ensure_schema(at_release_3)
    _alembic(at_release_3, "downgrade", RELEASE_3_HEAD)

    with at_release_3.connect() as conn:
        rows = dict(
            conn.execute(
                text(
                    "SELECT name, inventory FROM recipe_hops "
                    "WHERE id BETWEEN 9501 AND 9504"
                )
            ).fetchall()
        )
    assert rows == {
        "plain": "50",
        "decimal": "18.09",
        "negative": "-39.2",
        "zero": "0",
    }


def test_the_upgrade_is_idempotent_after_a_round_trip(at_release_3):
    ensure_schema(at_release_3)
    _alembic(at_release_3, "downgrade", RELEASE_3_HEAD)
    ensure_schema(at_release_3)
    assert _version(at_release_3) == CHAIN_HEAD
    assert set(FK_INDEXES) <= _indexes(at_release_3)


# --------------------------------------------------------------------------
# small fixtures the inserts above need
# --------------------------------------------------------------------------


def _a_recipe(engine):
    with engine.begin() as conn:
        return conn.execute(
            text(
                "INSERT INTO recipes (name, type, brewer, batch_size, boil_size, "
                "boil_time, efficiency) VALUES "
                "('T4 fixture', 'All Grain', 'me', 20, 25, 60, 75) RETURNING id"
            )
        ).scalar()


def _a_supplier(engine):
    with engine.begin() as conn:
        return conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, "
                "country_code, currency, is_active) VALUES "
                "('T4 fixture supplier', 'http://example.com', 'NOR', 'NOK', "
                "true) RETURNING id"
            )
        ).scalar()
