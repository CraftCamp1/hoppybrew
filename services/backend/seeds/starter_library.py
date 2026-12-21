"""Put the starter ingredient library (``starter_library_data``) into a database.

Two ways in:

* :func:`seed_fresh_database` -- what migration ``0095_starter_library`` runs,
  once. It seeds only a **brand-new** database: one with no users (``"user"``),
  no recipes
  and nothing in any of the five library tables (``library_fermentables``,
  ``library_hops``, ``library_yeasts``, ``library_miscs``, ``yeast_strains``).
  Anything in any of them means an install somebody already uses, and the
  migration then adds nothing at all. Being a migration is what keeps a
  deleted entry deleted: it runs exactly once per database, as the
  ``0042_seed_catalog`` water profiles and fermentation templates do, so there
  is no boot-time "make sure it exists" that would bring an entry back.

* :func:`add_missing` -- ``python -m seeds starter_library``, for an existing
  install that wants the starter set anyway. It adds the entries whose names
  are not in their table yet (compared without case) and changes nothing else,
  so running it twice adds nothing the second time.

Starter entries are ordinary rows: editable and deletable like the brewer's
own. The library tables have no "built-in" or "source" column to mark them,
and none is needed: nothing in the app treats them differently.

Written with SQLAlchemy Core on lightweight ``sa.table`` definitions naming only
the columns set here, not the ORM models: the migration must keep working when
a later revision adds a column to a model (an ORM insert would name a column
that ``0095`` has not got yet).
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

import sqlalchemy as sa

from modules.colour import ebc_to_srm, to_lovibond
from seeds.starter_library_data import FERMENTABLES, HOPS, MISCS, YEASTS

#: Extract potential of sucrose, in points per pound per US gallon: the
#: 100 % that ``yield_percent`` is a share of (``modules.brew_losses``).
SUCROSE_PPG = 46.0

#: The tables that must all be empty for a database to count as brand new.
FRESH_INSTALL_TABLES = (
    "user",
    "recipes",
    "library_fermentables",
    "library_hops",
    "library_yeasts",
    "library_miscs",
    "yeast_strains",
)

_COMMON = ("name", "aliases", "description", "price_currency", "is_active")

FERMENTABLES_TABLE = sa.table(
    "library_fermentables",
    *(sa.column(name) for name in _COMMON if name != "aliases"),
    sa.column("aliases", sa.JSON()),
    sa.column("type"),
    sa.column("category"),
    sa.column("color_ebc_min"),
    sa.column("color_ebc_max"),
    sa.column("color_srm_min"),
    sa.column("color_srm_max"),
    sa.column("color_lovibond"),
    sa.column("yield_percent"),
    sa.column("potential"),
    sa.column("max_in_batch_percent"),
    sa.column("recommend_mash"),
    sa.column("add_after_boil"),
    sa.column("usage_notes"),
)

HOPS_TABLE = sa.table(
    "library_hops",
    *(sa.column(name) for name in _COMMON if name != "aliases"),
    sa.column("aliases", sa.JSON()),
    sa.column("type"),
    sa.column("form"),
    sa.column("origin"),
    sa.column("alpha_acid_min"),
    sa.column("alpha_acid_max"),
    sa.column("alpha_acid_typical"),
    sa.column("beta_acid_min"),
    sa.column("beta_acid_max"),
    sa.column("flavor_profile", sa.JSON()),
    sa.column("beer_styles"),
)

YEASTS_TABLE = sa.table(
    "library_yeasts",
    *(sa.column(name) for name in _COMMON if name != "aliases"),
    sa.column("aliases", sa.JSON()),
    sa.column("type"),
    sa.column("attenuation_min"),
    sa.column("attenuation_max"),
    sa.column("attenuation_typical"),
    sa.column("temp_min"),
    sa.column("temp_max"),
    sa.column("temp_optimal_min"),
    sa.column("temp_optimal_max"),
    sa.column("alcohol_tolerance"),
    sa.column("flocculation"),
    sa.column("produces_esters"),
    sa.column("produces_phenols"),
    sa.column("beer_styles"),
)

MISCS_TABLE = sa.table(
    "library_miscs",
    *(sa.column(name) for name in _COMMON if name != "aliases"),
    sa.column("aliases", sa.JSON()),
    sa.column("type"),
    sa.column("use"),
    sa.column("use_for"),
    sa.column("amount_typical"),
    sa.column("amount_unit"),
    sa.column("amount_per_liter"),
    sa.column("usage_notes"),
)

YEAST_STRAINS_TABLE = sa.table(
    "yeast_strains",
    sa.column("name"),
    sa.column("type"),
    sa.column("min_temperature"),
    sa.column("max_temperature"),
    sa.column("flocculation"),
    sa.column("attenuation_min"),
    sa.column("attenuation_max"),
    sa.column("alcohol_tolerance"),
    sa.column("best_for"),
    sa.column("notes"),
    sa.column("created_at"),
    sa.column("updated_at"),
)


# ---------------------------------------------------------------------------
# rows
# ---------------------------------------------------------------------------


def _common(entry: Dict[str, Any]) -> Dict[str, Any]:
    # The columns whose model default lives in Python (``default=...``), and
    # that the API's read schema needs non-null, are set here explicitly:
    # a Core insert does not run the ORM model's defaults.
    return {
        "name": entry["name"],
        "aliases": list(entry.get("aliases", [])),
        "description": entry.get("description"),
        "price_currency": "EUR",
        "is_active": True,
    }


def potential_from_yield(yield_percent: float) -> float:
    """Specific gravity of 1 lb in 1 US gallon, from the extract yield in %."""
    return round(1 + yield_percent / 100.0 * SUCROSE_PPG / 1000.0, 3)


def _float_or_none(value: Any):
    return None if value is None else float(value)


def _strength(entry: Dict[str, Any]) -> Dict[str, Any]:
    """A fermentable's ``yield_percent`` and ``potential``.

    A malt or a sugar states its yield and the potential follows from it. A
    juice states its own specific gravity as the potential and has no yield.
    An entry with neither (a sweetener yeast does not ferment) gets neither.
    """
    yield_percent = entry.get("yield_percent")
    potential = entry.get("potential")
    if potential is None and yield_percent is not None:
        potential = potential_from_yield(yield_percent)
    return {
        "yield_percent": _float_or_none(yield_percent),
        "potential": potential,
    }


def fermentable_rows() -> List[Dict[str, Any]]:
    rows = []
    for entry in FERMENTABLES:
        ebc_min, ebc_max = entry["ebc"]
        rows.append(
            dict(
                _common(entry),
                type=entry["type"],
                category=entry["category"],
                color_ebc_min=float(ebc_min),
                color_ebc_max=float(ebc_max),
                # SRM beside the EBC, rounded as the Brewfather importer
                # rounds it since #557, and the Lovibond of the middle.
                color_srm_min=round(ebc_to_srm(ebc_min), 2),
                color_srm_max=round(ebc_to_srm(ebc_max), 2),
                color_lovibond=round(to_lovibond((ebc_min + ebc_max) / 2, "ebc"), 1),
                **_strength(entry),
                max_in_batch_percent=_float_or_none(entry.get("max_in_batch_percent")),
                recommend_mash=entry.get("recommend_mash", True),
                add_after_boil=False,
                usage_notes=entry.get("usage_notes"),
            )
        )
    return rows


def hop_rows() -> List[Dict[str, Any]]:
    rows = []
    for entry in HOPS:
        alpha_min, alpha_max, alpha_typical = entry["alpha"]
        beta_min, beta_max = entry["beta"]
        rows.append(
            dict(
                _common(entry),
                type=entry["type"],
                form="pellet",
                origin=entry["origin"],
                alpha_acid_min=alpha_min,
                alpha_acid_max=alpha_max,
                alpha_acid_typical=alpha_typical,
                beta_acid_min=beta_min,
                beta_acid_max=beta_max,
                flavor_profile=list(entry["flavor_profile"]),
                beer_styles=entry["beer_styles"],
            )
        )
    return rows


def yeast_rows() -> List[Dict[str, Any]]:
    rows = []
    for entry in YEASTS:
        att_min, att_max, att_typical = entry["attenuation"]
        temp_min, temp_max = entry["temp"]
        opt_min, opt_max = entry["temp_optimal"]
        rows.append(
            dict(
                _common(entry),
                type=entry["type"],
                attenuation_min=float(att_min),
                attenuation_max=float(att_max),
                attenuation_typical=float(att_typical),
                temp_min=float(temp_min),
                temp_max=float(temp_max),
                temp_optimal_min=float(opt_min),
                temp_optimal_max=float(opt_max),
                alcohol_tolerance=float(entry["alcohol_tolerance"]),
                flocculation=entry["flocculation"],
                produces_esters=entry["esters"],
                produces_phenols=entry["phenols"],
                beer_styles=entry["beer_styles"],
            )
        )
    return rows


def misc_rows() -> List[Dict[str, Any]]:
    rows = []
    for entry in MISCS:
        amount, unit = entry["amount"]
        rows.append(
            dict(
                _common(entry),
                type=entry["type"],
                use=entry["use"],
                use_for=entry["use_for"],
                amount_typical=float(amount),
                amount_unit=unit,
                amount_per_liter=entry["per_litre"],
                usage_notes=entry.get("usage_notes"),
            )
        )
    return rows


def yeast_strain_rows() -> List[Dict[str, Any]]:
    """The same generic yeasts, for the yeast-management reference table.

    No laboratory, product code, form or viability figures: these are types,
    not packets. ``created_at``/``updated_at`` are NOT NULL there with only a
    Python default, so the database's clock fills them.
    """
    return [
        {
            "name": entry["name"],
            "type": entry["type"],
            "min_temperature": float(entry["temp"][0]),
            "max_temperature": float(entry["temp"][1]),
            "flocculation": entry["flocculation"],
            "attenuation_min": float(entry["attenuation"][0]),
            "attenuation_max": float(entry["attenuation"][1]),
            "alcohol_tolerance": float(entry["alcohol_tolerance"]),
            "best_for": entry["beer_styles"],
            "notes": entry["description"],
            "created_at": sa.func.now(),
            "updated_at": sa.func.now(),
        }
        for entry in YEASTS
    ]


#: (key in the result, table, rows) in insert order.
def _plan():
    return (
        ("fermentables", FERMENTABLES_TABLE, fermentable_rows()),
        ("hops", HOPS_TABLE, hop_rows()),
        ("yeasts", YEASTS_TABLE, yeast_rows()),
        ("miscs", MISCS_TABLE, misc_rows()),
        ("yeast_strains", YEAST_STRAINS_TABLE, yeast_strain_rows()),
    )


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------


def is_fresh_database(connection) -> bool:
    """No users, no recipes and an empty library: nobody has used it yet."""
    for table in FRESH_INSTALL_TABLES:
        if connection.execute(sa.text(f'SELECT 1 FROM "{table}" LIMIT 1')).first() is not None:
            return False
    return True


def _insert(connection, table, rows: Iterable[Dict[str, Any]]) -> int:
    count = 0
    for row in rows:
        # One row per statement: the yeast strains' ``now()`` values are SQL
        # expressions, which a multi-row executemany cannot carry.
        connection.execute(table.insert().values(**row))
        count += 1
    return count


def seed_fresh_database(connection) -> Dict[str, int]:
    """Seed the whole starter library into a brand-new database.

    Returns the count per kind; all zero when the database is not brand new,
    in which case nothing at all was written. Does not commit: the migration's
    transaction (or the caller's) does.
    """
    if not is_fresh_database(connection):
        return {key: 0 for key, _table, _rows in _plan()}
    return {key: _insert(connection, table, rows) for key, table, rows in _plan()}


def add_missing(session) -> Dict[str, int]:
    """``python -m seeds starter_library``: add the starter entries not there yet.

    An entry counts as there when its table has a row with the same name,
    ignoring case. Commits. Returns how many were added per kind.
    """
    connection = session.connection()
    added: Dict[str, int] = {}
    for key, table, rows in _plan():
        names = {
            (name or "").strip().lower()
            for (name,) in connection.execute(sa.select(table.c.name))
        }
        missing = [row for row in rows if row["name"].lower() not in names]
        added[key] = _insert(connection, table, missing)
    session.commit()
    return added


def total(counts: Dict[str, int]) -> int:
    return sum(counts.values())


__all__ = [
    "FRESH_INSTALL_TABLES",
    "add_missing",
    "fermentable_rows",
    "hop_rows",
    "is_fresh_database",
    "misc_rows",
    "potential_from_yield",
    "seed_fresh_database",
    "yeast_rows",
    "yeast_strain_rows",
]
