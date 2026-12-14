"""What ``0090_rounding_leftovers`` does to a PostgreSQL schema and its rows.

``0090`` (#622, #618) changes the type of three columns and has four data
steps. Proved on a real server, on a database that looks like live's at
``0089``: supplier products priced per gram, recipe and batch hops from a
BeerXML file and from Brewfather, beer styles with the recipes' copies of
them, library fermentables:

- every column arrives as the type the model declares, and goes back;
- no value is changed by a cast, and no other column of the tables is touched;
- each data step changes exactly the rows its rule names, logs the count, and
  leaves the rows the rule does not name alone;
- a second run is harmless in both directions;
- the downgrade rounds and says so, gives every row whose type it changes
  back the value it had, and stops before altering anything when a value
  will not go back.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "0090_rounding_leftovers migration tests",
)

LEFTOVERS = "0090_rounding_leftovers"
PREVIOUS_HEAD = "0089_column_types"
CHAIN_HEAD = chain_head()

# ``(data_type, numeric_precision, numeric_scale)`` from information_schema.
INTEGER = ("integer", 32, 0)
DOUBLE = ("double precision", 53, None)

BEFORE = {
    ("supplier_products", "price_per_unit"): ("numeric", 10, 4),
    ("recipe_hops", "time"): INTEGER,
    ("inventory_hops", "time"): INTEGER,
}
AFTER = {
    ("supplier_products", "price_per_unit"): ("numeric", 14, 8),
    ("recipe_hops", "time"): DOUBLE,
    ("inventory_hops", "time"): DOUBLE,
}

# What each table's rows are compared by, with the columns 0090 writes left out.
WRITTEN = {
    "supplier_products": ("price_per_unit",),
    "recipe_hops": ("time",),
    "inventory_hops": ("time",),
    "beer_styles": ("ibu_min", "ibu_max"),
    "library_fermentables": ("color_srm_min", "color_srm_max"),
    "styles": (),
    "recipes": (),
    "batches": (),
}


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_leftovers_%s" % uuid.uuid4().hex[:10]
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


def _set_version(engine, revision):
    with engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": revision})


def _columns(engine):
    found = {}
    with engine.connect() as conn:
        for table, column in BEFORE:
            found[(table, column)] = tuple(
                conn.execute(
                    text(
                        "SELECT data_type, numeric_precision, numeric_scale "
                        "FROM information_schema.columns WHERE table_schema = 'public' "
                        "AND table_name = :t AND column_name = :c"
                    ),
                    {"t": table, "c": column},
                ).one()
            )
    return found


def _others(engine):
    """Per table: a checksum of every row with 0090's columns left out."""
    sums = {}
    with engine.connect() as conn:
        for table, written in WRITTEN.items():
            minus = "".join(" - '%s'" % column for column in written)
            sums[table] = tuple(
                conn.execute(
                    text(
                        "SELECT md5(coalesce(string_agg(md5((to_jsonb(t)%s)::text), '' "
                        'ORDER BY id), \'\')), count(*) FROM "%s" t' % (minus, table)
                    )
                ).one()
            )
    return sums


def _values(engine, table, columns, key="name"):
    """``{key: (columns...)}`` for every row of ``table``."""
    with engine.connect() as conn:
        rows = conn.execute(
            text('SELECT "%s", %s FROM "%s" ORDER BY id' % (key, ", ".join(columns), table))
        ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


def _state(engine):
    """The three column types, and every row of the tables 0090 writes."""
    rows = {}
    with engine.connect() as conn:
        for table in WRITTEN:
            rows[table] = {
                row_id: row
                for row_id, row in conn.execute(
                    text('SELECT id, to_jsonb(t) FROM "%s" t ORDER BY id' % table)
                )
            }
    return _columns(engine), rows


# --------------------------------------------------------------------------
# a database that looks like live's, at the revision before this one
# --------------------------------------------------------------------------

# name, price, package_size_value, price_per_unit as NUMERIC(10, 4) holds it
PRODUCTS = (
    # 38.90 over 25 000 g is 0.001556.
    ("Pilsner 25 kg", "38.90", "25000", "0.0016"),
    # 11.80 over 200 g is 0.059 exactly: four places were enough.
    ("Saaz 200 g", "11.80", "200", "0.0590"),
    # 12.50 over 300 g is 0.041666...
    ("Hallertau 300 g", "12.50", "300", "0.0417"),
    # The shop's per-kg quote (1.50 / kg), not this pack's price: left alone.
    ("Munich 25 kg", "38.90", "25000", "0.0015"),
    # No size to divide by.
    ("Yeast pack", "5.00", None, "0.0500"),
    # Nothing stored.
    ("Irish Moss 100 g", "3.00", "100", None),
)

# name, time as the INTEGER column holds it, display_time -- recipe side
RECIPE_HOPS = (
    # BeerXML 7.5 min: PostgreSQL made it 8 (a half goes to the even number).
    ("Saaz", 8, "7.5 min"),
    ("Hallertau", 2, "2.5"),
    ("Tettnang", 12, "12,5 mins"),
    # Whole all along.
    ("Cascade", 60, "60 min"),
    # 5 is not what 7.5 rounds to: an edit, kept.
    ("Citra", 5, "7.5 min"),
    # A dry hop: BeerXML gives days in display_time, minutes in time.
    ("Mosaic", 5040, "3.5 days"),
    # Brewfather: int() cut 7.5 to 7 and there is no display_time.
    ("Brewfather Saaz", 7, None),
)

# name, time, display_time -- the batch's copies
BATCH_HOPS = (
    ("Saaz", 8, "7.5 min"),
    ("Cascade", 60, "60 min"),
    # What copy_ingredients_to_batch writes for a hop without one.
    ("Brewfather Saaz", 7, ""),
)

# name, ibu_min, ibu_max as stored, [(styles.ibu_min, styles.ibu_max) per recipe]
STYLES = (
    # Imported from Brewfather twice, 30.5-45.5 both times: int() made it 30-45.
    ("Czech Premium Pale Lager", 30, 45, [("30.5", "45.5"), ("30.5", "45.5")]),
    # Whole numbers: nothing lost.
    ("German Pils", 22, 40, [("22", "40")]),
    # The recipes disagree on the minimum; the maximum is whole.
    ("Disputed Bitter", 18, 27, [("18.5", "27"), ("18.25", "27")]),
    # Edited on the Beer Styles page since: 20 is not 18.5 cut.
    ("Edited Stout", 20, 30, [("18.5", "30")]),
    # Already has its decimals (a CSV import since 0085).
    ("Kolsch", "7.5", 30, [("7.5", "30")]),
    # No recipe points at it.
    ("Unused Style", 10, 20, []),
)

# name, ebc_min, srm_min, ebc_max, srm_max
FERMENTABLES = (
    # Created with EBC 0 before #618's fix.
    ("Dextrose", 0, None, 0, None),
    # The minimum alone.
    ("Rice Hulls", 0, None, 2, 1.02),
    # An SRM was sent with it.
    ("Lactose", 0, 0, 0, 0),
    # No colour at all.
    ("Unknown Sugar", None, None, None, None),
    # Another gap, not #618's: an EBC whose SRM is missing for another reason.
    ("Pale Malt", 6, None, 8, None),
)


@pytest.fixture
def seeded(pg_engine):
    """The schema at 0089, holding what 0090's rules are about."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        supplier = conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, country_code, "
                "currency, is_active) VALUES ('Test Malt Shop', 'https://shop.example', "
                "'SK', 'EUR', true) RETURNING id"
            )
        ).scalar()
        for name, price, size, per_unit in PRODUCTS:
            conn.execute(
                text(
                    "INSERT INTO supplier_products (supplier_id, product_url, name, "
                    "currency, in_stock, match_status, manually_reviewed, price, "
                    "package_size_value, price_per_unit) VALUES (:s, :u, :n, 'EUR', "
                    "true, 'pending', false, :p, :v, :ppu)"
                ),
                {
                    "s": supplier, "u": "https://shop.example/%s" % name, "n": name,
                    "p": Decimal(price), "v": None if size is None else Decimal(size),
                    "ppu": None if per_unit is None else Decimal(per_unit),
                },
            )

        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Hop Times', false, 23) RETURNING id"
            )
        ).scalar()
        for name, time, display_time in RECIPE_HOPS:
            conn.execute(
                text(
                    "INSERT INTO recipe_hops (recipe_id, name, amount, use, time, "
                    "display_time) VALUES (:r, :n, 30, 'Boil', :t, :d)"
                ),
                {"r": recipe, "n": name, "t": time, "d": display_time},
            )
        batch = conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date) VALUES (:r, 'Hop Times', 1, 23, "
                "'planning', 'Brewer', '2026-12-01') RETURNING id"
            ),
            {"r": recipe},
        ).scalar()
        for name, time, display_time in BATCH_HOPS:
            conn.execute(
                text(
                    "INSERT INTO inventory_hops (batch_id, name, amount, use, time, "
                    "display_time, display_amount, inventory) VALUES (:b, :n, 30, "
                    "'Boil', :t, :d, '', 0.0)"
                ),
                {"b": batch, "n": name, "t": time, "d": display_time},
            )

        for name, ibu_min, ibu_max, copies in STYLES:
            style = conn.execute(
                text(
                    "INSERT INTO beer_styles (name, ibu_min, ibu_max) "
                    "VALUES (:n, :lo, :hi) RETURNING id"
                ),
                {"n": name, "lo": Decimal(str(ibu_min)), "hi": Decimal(str(ibu_max))},
            ).scalar()
            for copy_min, copy_max in copies:
                imported = conn.execute(
                    text(
                        "INSERT INTO recipes (name, is_batch, batch_size, style_id) "
                        "VALUES (:n, false, 23, :s) RETURNING id"
                    ),
                    {"n": name, "s": style},
                ).scalar()
                conn.execute(
                    text(
                        "INSERT INTO styles (name, style_guide, ibu_min, ibu_max, "
                        "recipe_id) VALUES (:n, 'BJCP 2015', :lo, :hi, :r)"
                    ),
                    {"n": name, "lo": copy_min, "hi": copy_max, "r": imported},
                )

        for name, ebc_min, srm_min, ebc_max, srm_max in FERMENTABLES:
            conn.execute(
                text(
                    "INSERT INTO library_fermentables (name, color_ebc_min, "
                    "color_srm_min, color_ebc_max, color_srm_max) "
                    "VALUES (:n, :e1, :s1, :e2, :s2)"
                ),
                {"n": name, "e1": ebc_min, "s1": srm_min, "e2": ebc_max, "s2": srm_max},
            )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0090`` follows ``0089`` and is at or before the head.

    This was the head tripwire until ``0091_order_vat_currency`` (#688)
    went on top; the tripwire now lives in
    ``test_order_vat_currency_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, LEFTOVERS]
    assert revisions.index(LEFTOVERS) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_upgrade_changes_the_three_columns_and_the_downgrade_puts_them_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == BEFORE

    _alembic(pg_engine, "upgrade", LEFTOVERS)
    assert _columns(pg_engine) == AFTER
    assert _version(pg_engine) == LEFTOVERS

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == BEFORE
    assert _version(pg_engine) == PREVIOUS_HEAD

    _alembic(pg_engine, "upgrade", LEFTOVERS)
    assert _columns(pg_engine) == AFTER


def test_the_models_and_the_upgraded_schema_agree(pg_engine):
    """``alembic check`` through this revision: autogenerate finds nothing.

    To the head of the chain, not to ``0090`` itself: the models are the
    head's, and ``0091_order_vat_currency`` added columns after this one.
    """
    from modules.schema_manager import schema_diff

    _alembic(pg_engine, "upgrade", CHAIN_HEAD)

    with pg_engine.connect() as conn:
        assert schema_diff(conn) == []


def test_the_columns_take_decimals_after_the_upgrade(seeded):
    _alembic(seeded, "upgrade", LEFTOVERS)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE supplier_products SET price_per_unit = 0.00155612 WHERE name = 'Yeast pack'")
        )
        conn.execute(text("UPDATE recipe_hops SET time = 0.25 WHERE name = 'Cascade'"))
        conn.execute(text("UPDATE inventory_hops SET time = 0.25 WHERE name = 'Cascade'"))

    assert _values(seeded, "supplier_products", ("price_per_unit",))["Yeast pack"] == (
        Decimal("0.00155612"),
    )
    assert _values(seeded, "recipe_hops", ("time",))["Cascade"] == (0.25,)
    assert _values(seeded, "inventory_hops", ("time",))["Cascade"] == (0.25,)


def test_no_other_column_of_any_table_is_touched(seeded):
    before = _others(seeded)
    assert before["recipe_hops"][1] == 7
    assert before["beer_styles"][1] == 6

    _alembic(seeded, "upgrade", LEFTOVERS)
    assert _others(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _others(seeded) == before


# --------------------------------------------------------------------------
# 1. a product's price per gram
# --------------------------------------------------------------------------


def test_a_price_per_unit_is_recomputed_where_the_price_still_knows_it(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", LEFTOVERS)

    after = {
        name: None if value is None else str(value)
        for name, (value,) in _values(seeded, "supplier_products", ("price_per_unit",)).items()
    }
    assert after == {
        "Pilsner 25 kg": "0.00155600",
        "Saaz 200 g": "0.05900000",
        "Hallertau 300 g": "0.04166667",
        "Munich 25 kg": "0.00150000",
        "Yeast pack": "0.05000000",
        "Irish Moss 100 g": None,
    }
    assert (
        "price_per_unit recomputed from price / package_size_value on 2 of 4 "
        "supplier product(s)" in caplog.text
    )


def test_the_sack_costs_its_price_again(seeded):
    _alembic(seeded, "upgrade", LEFTOVERS)

    with seeded.connect() as conn:
        total = conn.execute(
            text(
                "SELECT price_per_unit * package_size_value FROM supplier_products "
                "WHERE name = 'Pilsner 25 kg'"
            )
        ).scalar()
    assert round(total, 2) == Decimal("38.90")


def test_the_price_and_the_size_are_never_written(seeded):
    columns = ("price", "package_size_value")
    before = _values(seeded, "supplier_products", columns)

    _alembic(seeded, "upgrade", LEFTOVERS)
    assert _values(seeded, "supplier_products", columns) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _values(seeded, "supplier_products", columns) == before


# --------------------------------------------------------------------------
# 2. a hop's time
# --------------------------------------------------------------------------


def test_a_rounded_hop_time_takes_its_decimals_from_display_time(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", LEFTOVERS)

    assert _values(seeded, "recipe_hops", ("time",)) == {
        "Saaz": (7.5,),
        "Hallertau": (2.5,),
        "Tettnang": (12.5,),
        "Cascade": (60,),
        "Citra": (5,),
        "Mosaic": (5040,),
        "Brewfather Saaz": (7,),
    }
    assert _values(seeded, "inventory_hops", ("time",)) == {
        "Saaz": (7.5,),
        "Cascade": (60,),
        "Brewfather Saaz": (7,),
    }
    assert (
        "recipe_hops.time took its decimals back from display_time on 3 of 6 row(s)"
        in caplog.text
    )
    assert (
        "inventory_hops.time took its decimals back from display_time on 1 of 2 row(s)"
        in caplog.text
    )


def test_display_time_is_not_written(seeded):
    recipe_before = _values(seeded, "recipe_hops", ("display_time",))
    batch_before = _values(seeded, "inventory_hops", ("display_time",))

    _alembic(seeded, "upgrade", LEFTOVERS)

    assert _values(seeded, "recipe_hops", ("display_time",)) == recipe_before
    assert _values(seeded, "inventory_hops", ("display_time",)) == batch_before


# --------------------------------------------------------------------------
# 3. a Brewfather style's IBU
# --------------------------------------------------------------------------


def test_a_style_ibu_takes_its_decimals_from_the_recipes_copy(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", LEFTOVERS)

    after = {
        name: tuple(str(value) for value in values)
        for name, values in _values(seeded, "beer_styles", ("ibu_min", "ibu_max")).items()
    }
    assert after == {
        "Czech Premium Pale Lager": ("30.50", "45.50"),
        "German Pils": ("22.00", "40.00"),
        "Disputed Bitter": ("18.00", "27.00"),
        "Edited Stout": ("20.00", "30.00"),
        "Kolsch": ("7.50", "30.00"),
        "Unused Style": ("10.00", "20.00"),
    }
    assert (
        "beer_styles IBU took its decimals back from the recipes' copy "
        "on 1 of 5 style(s) that recipes keep a copy of" in caplog.text
    )


def test_the_recipes_copy_of_a_style_is_not_written(seeded):
    before = _values(seeded, "styles", ("ibu_min", "ibu_max"), key="id")

    _alembic(seeded, "upgrade", LEFTOVERS)

    assert _values(seeded, "styles", ("ibu_min", "ibu_max"), key="id") == before


# --------------------------------------------------------------------------
# 4. the SRM of EBC 0
# --------------------------------------------------------------------------


def test_srm_0_is_filled_in_beside_ebc_0(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", LEFTOVERS)

    columns = ("color_ebc_min", "color_srm_min", "color_ebc_max", "color_srm_max")
    assert _values(seeded, "library_fermentables", columns) == {
        "Dextrose": (0, 0, 0, 0),
        "Rice Hulls": (0, 0, 2, 1.02),
        "Lactose": (0, 0, 0, 0),
        "Unknown Sugar": (None, None, None, None),
        "Pale Malt": (6, None, 8, None),
    }
    assert (
        "SRM 0 filled in beside EBC 0 on library fermentables: "
        "2 color_srm_min, 1 color_srm_max" in caplog.text
    )


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless(seeded, caplog):
    _alembic(seeded, "upgrade", LEFTOVERS)
    with seeded.begin() as conn:
        # What the app may have written since, which a second run must not
        # "repair": a price per gram at four places beside its price, a whole
        # hop time beside a display_time with decimals.
        conn.execute(
            text("UPDATE supplier_products SET price_per_unit = 0.0016 WHERE name = 'Pilsner 25 kg'")
        )
        conn.execute(text("UPDATE recipe_hops SET time = 8 WHERE name = 'Saaz'"))
        conn.execute(text("UPDATE inventory_hops SET time = 8 WHERE name = 'Saaz'"))
        # And a style edited to the whole number on the Beer Styles page.
        conn.execute(
            text("UPDATE beer_styles SET ibu_min = 31 WHERE name = 'Czech Premium Pale Lager'")
        )
    before = _state(seeded)
    _set_version(seeded, PREVIOUS_HEAD)

    caplog.clear()
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", LEFTOVERS)

    assert _state(seeded) == before
    assert _version(seeded) == LEFTOVERS
    # Steps 1 and 2 did not run; 3 and 4 ran and found nothing.
    assert "price_per_unit recomputed" not in caplog.text
    assert "took its decimals back from display_time" not in caplog.text
    assert "on 0 of 5 style(s)" in caplog.text
    assert "0 color_srm_min, 0 color_srm_max" in caplog.text


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", LEFTOVERS)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    before = _state(seeded)
    _set_version(seeded, LEFTOVERS)

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _state(seeded) == before
    assert _version(seeded) == PREVIOUS_HEAD


# --------------------------------------------------------------------------
# going back
# --------------------------------------------------------------------------


def test_the_downgrade_gives_every_retyped_row_the_value_it_had(seeded, caplog):
    """A recomputed price per gram rounds back to its four places and a hop
    time that took its decimals back is cast to the whole number it was. The
    IBU and the SRM steps are not undone: the old schema holds them."""
    before = _state(seeded)
    _alembic(seeded, "upgrade", LEFTOVERS)

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    columns, rows = _state(seeded)
    assert columns == before[0]
    for table in ("supplier_products", "recipe_hops", "inventory_hops"):
        assert rows[table] == before[1][table], table
    assert _values(seeded, "beer_styles", ("ibu_min",))["Czech Premium Pale Lager"] == (
        Decimal("30.50"),
    )
    assert _values(seeded, "library_fermentables", ("color_srm_min",))["Dextrose"] == (0,)
    assert "rounding 2 supplier_products.price_per_unit value(s) to 4 decimals" in caplog.text
    assert "rounding 3 recipe_hops.time value(s) to a whole number" in caplog.text
    assert "rounding 1 inventory_hops.time value(s) to a whole number" in caplog.text


@pytest.mark.parametrize(
    "statement, problem",
    [
        (
            "UPDATE supplier_products SET price_per_unit = 999999.99996 WHERE name = 'Yeast pack'",
            r"supplier_products\.price_per_unit: 1 value\(s\) do not fit NUMERIC\(10, 4\)",
        ),
        (
            "UPDATE recipe_hops SET time = 3000000000 WHERE name = 'Cascade'",
            r"recipe_hops\.time: 1 value\(s\) do not fit INTEGER",
        ),
        (
            "UPDATE inventory_hops SET time = 'NaN' WHERE name = 'Cascade'",
            r"inventory_hops\.time: 1 value\(s\) do not fit INTEGER",
        ),
    ],
)
def test_a_value_that_will_not_go_back_stops_the_downgrade_before_any_change(
    seeded, statement, problem
):
    _alembic(seeded, "upgrade", LEFTOVERS)
    with seeded.begin() as conn:
        conn.execute(text(statement))

    with pytest.raises(RuntimeError, match=problem):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _columns(seeded) == AFTER
    assert _version(seeded) == LEFTOVERS
