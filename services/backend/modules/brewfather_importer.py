"""
Brewfather JSON importer.

Reads the JSON produced by Brewfather's "Export all" feature and creates the
equivalent HoppyBrew entities. Entities are loaded in dependency order:

    suppliers -> library ingredients -> stock items/transactions
    beer styles -> recipes (+ per-recipe equipment/mash/fermentation/water/style)
    batches    -> snapshot recipes + batch_ingredients + usage stock transactions

The functions in this module take an open SQLAlchemy session and return the
ORM objects they created; the caller owns commit/rollback.

Brewfather export shape (v3.0.0, top-level keys):
    data.inventory.{fermentables,hops,yeasts,miscs}
    data.profiles.{equipment,fermentation,mash,water,styles}
    data.recipes[]   each embeds equipment/mash/fermentation/water/style
    data.batches[]   each embeds a full recipe snapshot + batchFermentables/etc.

Importing the same export again adds nothing (#566). An inventory item is
recognised by the Brewfather ``_id`` kept in its library row's ``aliases``, a
batch by the one kept in ``brewfather_data.brewfather_id``, a recipe by its
name (the rule every recipe write follows); each one already there is left as
it is and listed in ``stats.skipped``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import String, cast
from sqlalchemy.orm import Session

from modules import tasting_service
from modules.batch_service import copy_ingredients_to_batch
from modules.brewfather_packaging import packaging_values
from modules.recipe_service import DuplicateRecipeName, ensure_name_free

from Database.Models import (
    Batches,
    BatchIngredient,
    BeerStyle,
    EquipmentProfiles,
    FermentationProfiles,
    FermentationSteps,
    LibraryFermentable,
    LibraryHop,
    LibraryMisc,
    LibraryYeast,
    MashProfiles,
    MashStep,
    RecipeFermentable,
    RecipeHop,
    RecipeMisc,
    RecipeYeast,
    Recipes,
    StockItem,
    StockTransaction,
    StyleCategory,
    StyleGuidelineSource,
    Styles,
    Supplier,
    WaterProfiles,
)
from Database.enums import TASTE_RATING_MAX, TASTE_RATING_MIN, BatchStatus
from modules.colour import COLOUR_SOURCE_BREWFATHER, colour_source_for, srm_to_ebc
from Database.timestamps import utc_now


# ---------------------------------------------------------------------------
# Stats / result
# ---------------------------------------------------------------------------


@dataclass
class ImportStats:
    suppliers: int = 0
    library_fermentables: int = 0
    library_hops: int = 0
    library_yeasts: int = 0
    library_miscs: int = 0
    stock_items: int = 0
    stock_transactions: int = 0
    beer_styles: int = 0
    recipes: int = 0
    batches: int = 0
    snapshot_recipes: int = 0
    batch_ingredients: int = 0
    skipped: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


# ---------------------------------------------------------------------------
# Value helpers
# ---------------------------------------------------------------------------


def _as_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _as_price(v: Any, precision: int, scale: int) -> Optional[float]:
    """``v`` as a price a ``NUMERIC(precision, scale)`` column can hold, or None.

    The catalogue prices and ``cost_per_unit`` were double precision until
    ``0080_money_numeric`` (#316), which stored anything. A NUMERIC column does
    not: PostgreSQL answers a number with too many integer digits with
    ``numeric field overflow`` and the whole import fails on one cell. A request
    body is bounded by its schema (#417); this file builds rows directly, so it
    bounds the price itself. A number no column can hold is treated like text
    that is not a number -- left out, as ``_as_float`` does.
    """
    number = _as_float(v)
    if number is None:
        return None
    limit = 10 ** (precision - scale)
    # Written this way round so NaN fails too. Rounded first because the
    # column rounds: 999999.99996 becomes a million at four decimals.
    if not abs(round(number, scale)) < limit:
        return None
    return number


def _as_int(v: Any) -> Optional[int]:
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        f = _as_float(v)
        return int(f) if f is not None else None


def _as_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in {"true", "yes", "1", "y"}
    return None


def _as_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _image_url(v: Any) -> Optional[str]:
    """Brewfather's ``img`` as an ``image_url`` a browser can load, or None.

    A Brewfather export does not carry the recipe photo, only where Brewfather
    keeps it: a bare storage path such as
    ``users/<uid>/images/recipes/<recipe id>/<image id>.jpeg`` (every one of the
    30 non-empty ``img`` values on the self-hosted install has that shape,
    #382). That is a key inside Brewfather's own storage, not a URL: the export
    names no host and carries no access token to fetch it with, so it can never
    resolve here. The app serves no ``users/`` route, and the browser resolves
    the path against the page it is on (``/recipes/users/...``) and gets a 404. Storing it made the column
    claim a photo the install does not have.

    So only an absolute ``http(s)://`` URL is kept, because that is the one
    shape the browser can fetch as it stands, should an export ever carry one.
    Everything else is dropped and the recipe gets the colour glass like any
    recipe without a photo. Nothing is lost by dropping it: the export file
    still holds the path if the photos are ever imported properly (option 1 on
    #382).
    """
    url = _as_str(v)
    if url is None:
        return None
    if url.lower().startswith(("http://", "https://")):
        return url
    return None


def _coalesce_name(*parts: Any, fallback: str) -> str:
    for part in parts:
        value = _as_str(part)
        if value:
            return value
    return fallback


def _ms_to_datetime(v: Any) -> Optional[datetime]:
    """Brewfather timestamps are epoch-ms integers (or 0/None for unset).

    The instant, in UTC (#318). This was ``datetime.fromtimestamp`` -- the
    container's local wall clock, naive -- which on live was UTC only because
    the container has no ``TZ``. A day (``_ms_to_date``) is still the UTC day,
    as it was on live.
    """
    if not v:
        return None
    try:
        return datetime.fromtimestamp(int(v) / 1000.0, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def _ms_to_date(v: Any) -> Optional[date]:
    dt = _ms_to_datetime(v)
    return dt.date() if dt else None


def _ebc_from_srm(srm: Optional[float]) -> Optional[float]:
    if srm is None:
        return None
    return round(srm_to_ebc(srm), 2)


def _unique_name(
    session: Session,
    model,
    base_name: Optional[str],
    *,
    fallback: str,
    current_id: Optional[int] = None,
) -> str:
    name = _coalesce_name(base_name, fallback=fallback)
    candidate = name
    suffix = 2
    while True:
        query = session.query(model).filter(model.name == candidate)
        if current_id is not None:
            query = query.filter(model.id != current_id)
        if query.first() is None:
            return candidate
        candidate = f"{name} ({suffix})"
        suffix += 1


def _profile_matches(existing, fields: Dict[str, Any]) -> bool:
    return all(getattr(existing, key) == value for key, value in fields.items())


def _base_equipment_name(name: Optional[str]) -> str:
    """A profile name with any ``(2)``..``(23)`` suffix and its case stripped.

    That suffix is ``_unique_name``'s, not the brewer's: it is what this
    importer appended every time its own match failed. Matching on the base
    name is therefore matching on what Brewfather actually sent.
    """
    cleaned = _coalesce_name(name, fallback="Imported equipment")
    return re.sub(r"\s*\(\d+\)$", "", cleaned).strip().lower()


#: A capacity stated at the end of a profile name: "... 70L", "... 30 l",
#: "... 40". Deliberately a copy of the rule in migration
#: ``0078_equipment_merge``, which cannot import this module: a migration that
#: imports app code breaks the first time the models move underneath it, and
#: the whole chain is written against raw SQL for that reason. Both are tested.
_CAPACITY_IN_NAME = re.compile(r"(\d+(?:[.,]\d+)?)\s*[lL]?$")


def capacity_from_name(name: Optional[str]) -> Optional[float]:
    """The litres a profile name states, or None when it states none.

    "Kettle 70L" -> 70.0; "Kettle" -> None. This is how an
    imported profile gets a capacity, because Brewfather exports no such field
    -- see ``_equipment_hardware_fields``.
    """
    match = _CAPACITY_IN_NAME.search((name or "").strip())
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:  # pragma: no cover - the regex already guarantees this
        return None


def _hop_utilization_percent(value: Any) -> Optional[float]:
    """Brewfather's utilisation factor as the percentage this column holds.

    It sends 1.0 for "no adjustment"; the column is a ``Percentage`` (0-100),
    so 1.0 means 100 -- and all 40 live rows currently claim 1 % utilisation.
    A value above 1.5 is already a percentage and is passed through, so a file
    written in either convention stays readable.
    """
    factor = _as_float(value)
    if factor is None:
        return None
    return factor * 100.0 if factor <= 1.5 else factor


def _equipment_hardware_fields(bf_equip: Dict[str, Any]) -> Dict[str, Any]:
    """The Brewfather equipment block mapped onto the columns describing a pot.

    Four mappings were wrong before #451/#453, and every one is visible in live
    data because all 40 ``equipment`` rows came through here:

    - ``tun_volume`` was read from ``mashTunDeadSpace``. Those are different
      quantities, and ``lauter_deadspace`` -- the column that should hold the
      dead space -- was never written at all. "Kettle 70L, tun volume 10 L" on
      live is a dead space wearing the wrong label.
    - ``hop_utilization`` took Brewfather's factor as a percentage. See
      ``_hop_utilization_percent``.
    - ``top_up_kettle`` was read from ``postBoilKettleVol``, the volume *in*
      the kettle after the boil rather than water added to it -- which is why
      it equals the batch size on 23 of the 40 rows. Dropped: Brewfather has
      no field that means what this column means.
    - Everything used ``_as_int``, still truncating after #220 widened these
      columns to Float. ``boil_size`` on live shows it: 57.04 -> 57,
      28.25 -> 28, 32.8 -> 32.

    ``batchSize``, ``boilSize`` and ``boilTime`` are **not** mapped onto the
    profile at all. They describe the recipe, which already stores all three,
    and treating them as properties of the hardware is what turned 5 pots into
    40 rows.

    ``max_volume`` is **not** taken from ``boilSize`` either, and the first
    draft of this function did exactly that -- which rebuilt the bug in one
    line, because the same kettle boiling 57.04 L for one recipe and 32.8 L for
    the next would then be two pots again. Brewfather's equipment block has no
    vessel-capacity field; what it has is a per-recipe volume. The capacity is
    read from the name instead (``capacity_from_name``), which is stable across
    every recipe off that brewhouse, and left NULL when the name states none --
    "not set", for the brewer to fill in, never a guess and never 0.
    """
    return {
        "max_volume": capacity_from_name(bf_equip.get("name")),
        "tun_volume": _as_float(bf_equip.get("mashTunVolume")),
        "lauter_deadspace": _as_float(bf_equip.get("mashTunDeadSpace")),
        "trub_chiller_loss": _as_float(bf_equip.get("trubChillerLoss")),
        "evap_rate": _as_float(bf_equip.get("evaporationRate")),
        "calc_boil_volume": _as_bool(bf_equip.get("calcBoilVolume")),
        "hop_utilization": _hop_utilization_percent(bf_equip.get("hopUtilization")),
        "notes": _as_str(bf_equip.get("notes")),
    }


def _get_or_create_equipment_profile(
    session: Session, bf_equip: Dict[str, Any], owner_id: Optional[int] = None
) -> EquipmentProfiles:
    """Reuse the pot when we already have it; make a new one only then (#451).

    ``owner_id`` goes on a row this creates (#447). A pot that is reused keeps
    the owner it has: recognising somebody's kettle in an export does not
    make it the importer's. The same holds for mash and fermentation below.

    The old version matched on the name **and all twelve values**, and those
    twelve included ``batch_size``, ``boil_size``, ``boil_time`` and both
    efficiencies -- which differ on every recipe. The match therefore never
    succeeded, and it wrote ``Kettle 70L (7)`` instead. Every single
    time: 40 recipes, 40 rows, 5 actual pots.

    Matching is now on the base name plus the fields that describe the
    hardware. The efficiencies are deliberately **not** part of the identity --
    they are a brew-day measurement, they varied within every duplicate group
    on live, and making them identity would rebuild the bug this replaces.

    Mash and fermentation profiles got value-based matching in #137; equipment
    was left out, and this is that fix.
    """
    fields = _equipment_hardware_fields(bf_equip)
    base = _base_equipment_name(bf_equip.get("name"))
    # A field the incoming file does not carry cannot contradict a stored one:
    # an export without `mashTunVolume` must still match the pot it describes
    # rather than clone it with that column blank.
    stated = {key: value for key, value in fields.items() if value is not None}
    for existing in session.query(EquipmentProfiles).all():
        if _base_equipment_name(existing.name) != base:
            continue
        if _profile_matches(existing, stated):
            return existing
    row = EquipmentProfiles(
        name=_unique_name(
            session,
            EquipmentProfiles,
            bf_equip.get("name"),
            fallback="Imported equipment",
        ),
        brewhouse_efficiency=_as_float(bf_equip.get("brewhouseEfficiency")),
        mash_efficiency=_as_float(bf_equip.get("mashEfficiency")),
        owner_id=owner_id,
        **fields,
    )
    session.add(row)
    session.flush()
    return row


def _mash_steps_signature(
    bf_mash: Dict[str, Any],
) -> List[
    Tuple[
        Optional[str],
        Optional[int],
        Optional[int],
        Optional[int],
        Optional[str],
    ]
]:
    # The step *name* is deliberately not part of the signature: it is a label
    # ("Mash In" versus "Saccharification"), not part of the schedule, and
    # keeping it made two value-identical profiles import as two rows (#389).
    return [
        (
            _as_str(step.get("type")),
            _as_int(step.get("stepTime")),
            _as_int(step.get("stepTemp")),
            _as_int(step.get("rampTime")),
            _as_str(step.get("displayStepTemp")),
        )
        for step in (bf_mash.get("steps", []) or [])
    ]


def _get_or_create_mash_profile(
    session: Session, bf_mash: Dict[str, Any], owner_id: Optional[int] = None
) -> MashProfiles:
    name = _coalesce_name(bf_mash.get("name"), fallback="Imported mash")
    notes = _as_str(bf_mash.get("notes"))
    step_signature = _mash_steps_signature(bf_mash)
    # Reuse any existing profile with identical notes + ordered steps, matching
    # by value rather than name. Names are auto-suffixed "(N)" on import, so
    # name-matching never deduplicates value-identical profiles (issue #137).
    for existing in session.query(MashProfiles).all():
        existing_steps = (
            session.query(MashStep)
            .filter(MashStep.mash_id == existing.id)
            .order_by(MashStep.id)
            .all()
        )
        existing_signature = [
            (
                step.type,
                step.step_time,
                step.step_temp,
                step.ramp_time,
                step.display_step_temp,
            )
            for step in existing_steps
        ]
        if existing.notes == notes and existing_signature == step_signature:
            return existing
    row = MashProfiles(
        name=_unique_name(session, MashProfiles, name, fallback="Imported mash"),
        notes=notes,
        owner_id=owner_id,
    )
    session.add(row)
    session.flush()
    for bf_step in bf_mash.get("steps", []) or []:
        session.add(
            MashStep(
                mash_id=row.id,
                name=_as_str(bf_step.get("name")),
                type=_as_str(bf_step.get("type")),
                step_time=_as_int(bf_step.get("stepTime")),
                step_temp=_as_int(bf_step.get("stepTemp")),
                ramp_time=_as_int(bf_step.get("rampTime")),
                display_step_temp=_as_str(bf_step.get("displayStepTemp")),
            )
        )
    return row


def _fermentation_steps_signature(
    bf_ferm: Dict[str, Any],
) -> List[Tuple[Optional[str], Optional[float], Optional[int], int, Optional[float]]]:
    return [
        (
            (_as_str(step.get("type")) or "primary").lower(),
            _as_float(step.get("stepTemp")),
            _as_int(step.get("stepTime")),
            _as_int(step.get("ramp")) or 0,
            _as_float(step.get("pressure")),
        )
        for step in (bf_ferm.get("steps", []) or [])
    ]


def _get_or_create_fermentation_profile(
    session: Session, bf_ferm: Dict[str, Any], owner_id: Optional[int] = None
) -> FermentationProfiles:
    name = _coalesce_name(bf_ferm.get("name"), fallback="Fermentation")
    is_pressurized = any(
        _as_float(step.get("pressure")) for step in bf_ferm.get("steps", []) or []
    )
    step_signature = _fermentation_steps_signature(bf_ferm)
    # Match by value (pressurized flag + ordered steps), not name — see #137.
    for existing in session.query(FermentationProfiles).all():
        existing_signature = [
            (
                step.step_type,
                float(step.temperature) if step.temperature is not None else None,
                step.duration_days,
                step.ramp_days,
                float(step.pressure_psi) if step.pressure_psi is not None else None,
            )
            for step in sorted(existing.steps, key=lambda s: s.step_order)
        ]
        if (
            existing.is_pressurized == is_pressurized
            and existing_signature == step_signature
        ):
            return existing
    row = FermentationProfiles(
        name=_unique_name(session, FermentationProfiles, name, fallback="Fermentation"),
        is_pressurized=is_pressurized,
        owner_id=owner_id,
    )
    session.add(row)
    session.flush()
    for idx, bf_step in enumerate(bf_ferm.get("steps", []) or []):
        session.add(
            FermentationSteps(
                fermentation_profile_id=row.id,
                step_order=idx,
                name=_as_str(bf_step.get("type")),
                step_type=(_as_str(bf_step.get("type")) or "primary").lower(),
                temperature=_as_float(bf_step.get("stepTemp")),
                duration_days=_as_int(bf_step.get("stepTime")),
                ramp_days=_as_int(bf_step.get("ramp")) or 0,
                pressure_psi=_as_float(bf_step.get("pressure")),
            )
        )
    return row


# ---------------------------------------------------------------------------
# Supplier
# ---------------------------------------------------------------------------


def get_or_create_supplier(
    session: Session, name: Optional[str], cache: Dict[str, Supplier]
) -> Optional[Supplier]:
    name = _as_str(name)
    if not name:
        return None
    key = name.casefold()
    if key in cache:
        return cache[key]
    existing = session.query(Supplier).filter(Supplier.name == name).one_or_none()
    if existing is None:
        existing = Supplier(name=name, is_active=True)
        session.add(existing)
        session.flush()
    cache[key] = existing
    return existing


# ---------------------------------------------------------------------------
# Library ingredients
# ---------------------------------------------------------------------------


def _alias_for_brewfather(bf_id: Optional[str]) -> List[Dict[str, str]]:
    if not bf_id:
        return []
    return [{"brewfather_id": bf_id}]


def _brewfather_ids(aliases: Any) -> List[str]:
    """The Brewfather ``_id``s a library row's ``aliases`` records.

    ``_alias_for_brewfather`` has written ``{"brewfather_id": <_id>}`` there on
    every import since the importer was added, so this is the stored identity a
    re-import is recognised by (#566).
    """
    if not isinstance(aliases, list):
        return []
    return [
        str(entry["brewfather_id"])
        for entry in aliases
        if isinstance(entry, dict) and entry.get("brewfather_id")
    ]


#: The library table each inventory category is imported into.
_LIBRARY_MODELS = {
    "fermentable": LibraryFermentable,
    "hop": LibraryHop,
    "yeast": LibraryYeast,
    "misc": LibraryMisc,
}


def _imported_library_rows(session: Session) -> Dict[str, Dict[str, Any]]:
    """Library rows an earlier import created, by category and Brewfather ``_id``.

    When an id is on more than one row -- an install that imported the same
    export twice before #566 -- the oldest row wins: that is the one the first
    import's stock and recipe lines point at.
    """
    found: Dict[str, Dict[str, Any]] = {}
    for category, model in _LIBRARY_MODELS.items():
        by_id: Dict[str, Any] = {}
        rows = (
            session.query(model)
            .filter(cast(model.aliases, String).like("%brewfather_id%"))
            .order_by(model.id.asc())
        )
        for row in rows:
            for bf_id in _brewfather_ids(row.aliases):
                by_id.setdefault(bf_id, row)
        found[category] = by_id
    return found


def import_library_fermentable(
    session: Session, bf: Dict[str, Any], supplier_cache: Dict[str, Supplier]
) -> LibraryFermentable:
    supplier = get_or_create_supplier(session, bf.get("supplier"), supplier_cache)
    # Brewfather's ``color`` is SRM ("Caramel 200", a 200 EBC malt, arrives as
    # 101.52 with ``lovibond`` 75.5 beside it), the same as a recipe
    # fermentable's -- see ``modules.colour``. It used to be written into the
    # EBC columns as it came, and halved again for the SRM ones (#427).
    srm = _as_float(bf.get("color"))
    ebc = _ebc_from_srm(srm)
    lov = _as_float(bf.get("lovibond"))
    row = LibraryFermentable(
        name=_as_str(bf.get("name")) or "Unknown fermentable",
        aliases=_alias_for_brewfather(bf.get("_id")),
        type=_as_str(bf.get("type")),
        origin=_as_str(bf.get("origin")),
        manufacturer=_as_str(bf.get("supplier")),
        supplier_id=supplier.id if supplier else None,
        color_ebc_min=ebc,
        color_ebc_max=ebc,
        color_srm_min=srm,
        color_srm_max=srm,
        color_lovibond=lov,
        yield_percent=_as_float(bf.get("potentialPercentage")),
        potential=_as_float(bf.get("potential")),
        moisture_max=_as_float(bf.get("moisture")),
        protein_max=_as_float(bf.get("protein")),
        friability_min=_as_float(bf.get("friability")),
        diastatic_power_min=_as_float(bf.get("diastaticPower")),
        max_in_batch_percent=_as_float(bf.get("maxInBatch")),
        recommend_mash=True,
        add_after_boil=False,
        description=_as_str(bf.get("notes")),
        usage_notes=_as_str(bf.get("userNotes")),
        substitutes=_as_str(bf.get("substitutes")),
        current_price=_as_price(bf.get("costPerAmount"), 12, 6),
        price_currency="EUR",
        is_active=True,
    )
    session.add(row)
    session.flush()
    return row


def import_library_hop(
    session: Session, bf: Dict[str, Any], supplier_cache: Dict[str, Supplier]
) -> LibraryHop:
    alpha = _as_float(bf.get("alpha"))
    row = LibraryHop(
        name=_as_str(bf.get("name")) or "Unknown hop",
        aliases=_alias_for_brewfather(bf.get("_id")),
        type=_as_str(bf.get("usage")),
        form=_as_str(bf.get("type")),
        origin=_as_str(bf.get("origin")),
        alpha_acid_min=alpha,
        alpha_acid_max=alpha,
        alpha_acid_typical=alpha,
        beta_acid_min=_as_float(bf.get("beta")),
        beta_acid_max=_as_float(bf.get("beta")),
        total_oil_min=_as_float(bf.get("oil")),
        total_oil_max=_as_float(bf.get("oil")),
        myrcene_min=_as_float(bf.get("myrcene")),
        myrcene_max=_as_float(bf.get("myrcene")),
        humulene_min=_as_float(bf.get("humulene")),
        humulene_max=_as_float(bf.get("humulene")),
        caryophyllene_min=_as_float(bf.get("caryophyllene")),
        caryophyllene_max=_as_float(bf.get("caryophyllene")),
        farnesene_min=_as_float(bf.get("farnesene")),
        farnesene_max=_as_float(bf.get("farnesene")),
        cohumulone_min=_as_float(bf.get("cohumulone")),
        cohumulone_max=_as_float(bf.get("cohumulone")),
        hsi=_as_float(bf.get("hsi")),
        description=_as_str(bf.get("notes")),
        usage_notes=_as_str(bf.get("userNotes")),
        substitutes=_as_str(bf.get("substitutes")),
        current_price=_as_price(bf.get("costPerAmount"), 12, 6),
        price_currency="EUR",
        is_active=True,
    )
    session.add(row)
    session.flush()
    return row


def import_library_yeast(
    session: Session, bf: Dict[str, Any], supplier_cache: Dict[str, Supplier]
) -> LibraryYeast:
    att = _as_float(bf.get("attenuation"))
    row = LibraryYeast(
        name=_as_str(bf.get("name")) or "Unknown yeast",
        aliases=_alias_for_brewfather(bf.get("_id")),
        product_id=_as_str(bf.get("productId")),
        type=_as_str(bf.get("type")),
        form=_as_str(bf.get("form")),
        laboratory=_as_str(bf.get("laboratory")),
        attenuation_min=_as_float(bf.get("minAttenuation")) or att,
        attenuation_max=_as_float(bf.get("maxAttenuation")) or att,
        attenuation_typical=att,
        temp_min=_as_float(bf.get("minTemp")),
        temp_max=_as_float(bf.get("maxTemp")),
        alcohol_tolerance=_as_float(bf.get("maxAbv")),
        flocculation=_as_str(bf.get("flocculation")),
        description=_as_str(bf.get("description")),
        usage_notes=_as_str(bf.get("userNotes")),
        current_price=_as_price(bf.get("costPerAmount"), 12, 6),
        price_currency="EUR",
        is_active=True,
    )
    session.add(row)
    session.flush()
    return row


def import_library_misc(
    session: Session, bf: Dict[str, Any], supplier_cache: Dict[str, Supplier]
) -> LibraryMisc:
    row = LibraryMisc(
        name=_as_str(bf.get("name")) or "Unknown misc",
        aliases=_alias_for_brewfather(bf.get("_id")),
        type=_as_str(bf.get("type")),
        use=_as_str(bf.get("use")),
        use_for=_as_str(bf.get("useFor")),
        amount_typical=_as_float(bf.get("amount")),
        amount_unit=_as_str(bf.get("unit")),
        amount_per_liter=_as_float(bf.get("amountPerL")),
        description=_as_str(bf.get("notes")),
        usage_notes=_as_str(bf.get("userNotes")),
        current_price=_as_price(bf.get("costPerAmount"), 12, 6),
        price_currency="EUR",
        is_active=True,
    )
    session.add(row)
    session.flush()
    return row


# ---------------------------------------------------------------------------
# Stock items & transactions (created on-the-fly when inventory > 0)
# ---------------------------------------------------------------------------


_CATEGORY_TO_UNIT = {
    "fermentable": "kg",
    "hop": "g",
    "yeast": "pkg",
    "misc": "g",
}


def _maybe_create_stock_item(
    session: Session,
    *,
    library_row,
    category: str,
    bf: Dict[str, Any],
    stats: ImportStats,
) -> None:
    """Create a StockItem + initial 'purchase' StockTransaction if inventory>0."""
    inventory = _as_float(bf.get("inventory"))
    cost_per_amount = _as_float(bf.get("costPerAmount"))
    if (inventory is None or inventory <= 0) and not cost_per_amount:
        return

    unit = _as_str(bf.get("unit")) or _CATEGORY_TO_UNIT.get(category, "g")
    stock = StockItem(
        name=library_row.name,
        category=category,
        subcategory=_as_str(bf.get("type")),
        default_unit=unit,
        library_fermentable_id=library_row.id if category == "fermentable" else None,
        library_hop_id=library_row.id if category == "hop" else None,
        library_yeast_id=library_row.id if category == "yeast" else None,
        library_misc_id=library_row.id if category == "misc" else None,
        is_active=True,
    )
    session.add(stock)
    session.flush()
    stats.stock_items += 1

    if inventory and inventory > 0:
        total_cost = (cost_per_amount or 0) * inventory or None
        session.add(
            StockTransaction(
                stock_item_id=stock.id,
                transaction_type="purchase",
                quantity=inventory,
                unit=unit,
                unit_cost=cost_per_amount,
                total_cost=total_cost,
                currency="EUR",
                lot_number=None,
                expiry_date=_ms_to_date(bf.get("bestBeforeDate")),
                manufacture_date=_ms_to_date(bf.get("manufacturingDate")),
                notes="Imported from Brewfather",
                created_by="brewfather_importer",
            )
        )
        stats.stock_transactions += 1


def import_inventory(
    session: Session, bf_data: Dict[str, Any], stats: ImportStats
) -> Dict[str, Dict[str, Any]]:
    """
    Returns a lookup keyed by BF `_id` → {library: <ORM>, category: str}
    so recipes/batches can resolve their line items to library rows.
    """
    supplier_cache: Dict[str, Supplier] = {}
    before = len(session.query(Supplier).all())

    lookup: Dict[str, Dict[str, Any]] = {}
    # An inventory item already imported -- recognised by its Brewfather
    # ``_id`` -- is left exactly as it is: no second library row, no second
    # stock item and, above all, no second opening purchase, which is what
    # counted the same stock twice (#566). Its recipe and batch lines still
    # resolve to the existing row through ``lookup``. Nothing is updated from
    # the newer file either: the stock has had its own life in the ledger
    # since, and a Brewfather inventory figure is not a ledger entry.
    already = _imported_library_rows(session)
    importers = (
        ("fermentables", "fermentable", import_library_fermentable,
         "library_fermentables"),
        ("hops", "hop", import_library_hop, "library_hops"),
        ("yeasts", "yeast", import_library_yeast, "library_yeasts"),
        ("miscs", "misc", import_library_misc, "library_miscs"),
    )
    kept: Dict[str, int] = {}

    for key, category, build, counter in importers:
        for bf in bf_data.get("inventory", {}).get(key, []) or []:
            bf_id = _as_str(bf.get("_id"))
            existing = already[category].get(bf_id) if bf_id else None
            if existing is not None:
                lookup[bf["_id"]] = {"library": existing, "category": category}
                kept[key] = kept.get(key, 0) + 1
                continue
            row = build(session, bf, supplier_cache)
            setattr(stats, counter, getattr(stats, counter) + 1)
            if bf_id:
                lookup[bf["_id"]] = {"library": row, "category": category}
                # The same ``_id`` twice in one file is one item, too.
                already[category][bf_id] = row
            _maybe_create_stock_item(
                session, library_row=row, category=category, bf=bf, stats=stats
            )

    if kept:
        counts = ", ".join(f"{count} {key}" for key, count in kept.items())
        stats.skipped.append(
            "Inventory already imported, left unchanged and its stock not "
            f"counted again: {counts}"
        )

    stats.suppliers = len(session.query(Supplier).all()) - before
    return lookup


# ---------------------------------------------------------------------------
# Beer styles (one BeerStyle row per unique (guide, name))
# ---------------------------------------------------------------------------


class BeerStyleResolver:
    """Lazily finds-or-creates BeerStyle rows keyed on (style_guide, name)."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self._source_cache: Dict[str, StyleGuidelineSource] = {}
        self._category_cache: Dict[Tuple[int, str], StyleCategory] = {}
        self._style_cache: Dict[Tuple[str, str], BeerStyle] = {}

    def _source(self, guide: Optional[str]) -> Optional[StyleGuidelineSource]:
        guide = _as_str(guide)
        if not guide:
            return None
        key = guide.casefold()
        if key in self._source_cache:
            return self._source_cache[key]
        existing = (
            self.session.query(StyleGuidelineSource)
            .filter(StyleGuidelineSource.name == guide)
            .one_or_none()
        )
        if existing is None:
            existing = StyleGuidelineSource(name=guide, is_active=True)
            self.session.add(existing)
            self.session.flush()
        self._source_cache[key] = existing
        return existing

    def _category(
        self, source: Optional[StyleGuidelineSource], name: Optional[str]
    ) -> Optional[StyleCategory]:
        name = _as_str(name)
        if not source or not name:
            return None
        key = (source.id, name.casefold())
        if key in self._category_cache:
            return self._category_cache[key]
        existing = (
            self.session.query(StyleCategory)
            .filter(
                StyleCategory.guideline_source_id == source.id,
                StyleCategory.name == name,
            )
            .one_or_none()
        )
        if existing is None:
            existing = StyleCategory(guideline_source_id=source.id, name=name)
            self.session.add(existing)
            self.session.flush()
        self._category_cache[key] = existing
        return existing

    def resolve(self, bf_style: Optional[Dict[str, Any]]) -> Optional[BeerStyle]:
        if not bf_style:
            return None
        name = _as_str(bf_style.get("name"))
        if not name:
            return None
        guide = _as_str(bf_style.get("styleGuide")) or ""
        key = (guide.casefold(), name.casefold())
        if key in self._style_cache:
            return self._style_cache[key]

        source = self._source(guide or None)
        category = self._category(source, bf_style.get("category"))
        existing = (
            self.session.query(BeerStyle)
            .filter(
                BeerStyle.name == name,
                BeerStyle.guideline_source_id == (source.id if source else None),
            )
            .one_or_none()
        )
        if existing is None:
            existing = BeerStyle(
                guideline_source_id=source.id if source else None,
                category_id=category.id if category else None,
                name=name,
                style_code=_as_str(bf_style.get("styleLetter")),
                subcategory=_as_str(bf_style.get("subCategory")),
                abv_min=_as_float(bf_style.get("abvMin")),
                abv_max=_as_float(bf_style.get("abvMax")),
                og_min=_as_float(bf_style.get("ogMin")),
                og_max=_as_float(bf_style.get("ogMax")),
                fg_min=_as_float(bf_style.get("fgMin")),
                fg_max=_as_float(bf_style.get("fgMax")),
                # NUMERIC(6, 2) since 0085: ``_as_int`` cut 18.5 to 18 (#622).
                ibu_min=_as_float(bf_style.get("ibuMin")),
                ibu_max=_as_float(bf_style.get("ibuMax")),
                color_min_srm=_as_float(bf_style.get("srmMin"))
                or _as_float(bf_style.get("lovibondMin")),
                color_max_srm=_as_float(bf_style.get("srmMax"))
                or _as_float(bf_style.get("lovibondMax")),
                color_min_ebc=_ebc_from_srm(_as_float(bf_style.get("srmMin"))),
                color_max_ebc=_ebc_from_srm(_as_float(bf_style.get("srmMax"))),
                description=_as_str(bf_style.get("overallImpression")),
                aroma=_as_str(bf_style.get("aroma")),
                appearance=_as_str(bf_style.get("appearance")),
                flavor=_as_str(bf_style.get("flavor")),
                mouthfeel=_as_str(bf_style.get("mouthfeel")),
                overall_impression=_as_str(bf_style.get("overallImpression")),
                history=_as_str(bf_style.get("history")),
                ingredients=_as_str(bf_style.get("characteristicIngredients")),
                comments=_as_str(bf_style.get("comment")),
                comparison=_as_str(bf_style.get("styleComparison")),
                examples=_as_str(bf_style.get("commercialExamples")),
                is_custom=False,
            )
            self.session.add(existing)
            self.session.flush()
        self._style_cache[key] = existing
        return existing


# ---------------------------------------------------------------------------
# Recipe ingredient line items (RecipeFermentable/Hop/Yeast/Misc)
# ---------------------------------------------------------------------------


def _lookup_stock_item(
    session: Session,
    library_lookup: Dict[str, Dict[str, Any]],
    parent_id: Optional[str],
) -> Optional[int]:
    """If the BF line item has a `_parent` linking back to a library entry
    that has a StockItem, return that stock item's id for FK snapshotting."""
    if not parent_id:
        return None
    entry = library_lookup.get(parent_id)
    if not entry:
        return None
    library_row = entry["library"]
    category = entry["category"]
    q = session.query(StockItem)
    if category == "fermentable":
        q = q.filter(StockItem.library_fermentable_id == library_row.id)
    elif category == "hop":
        q = q.filter(StockItem.library_hop_id == library_row.id)
    elif category == "yeast":
        q = q.filter(StockItem.library_yeast_id == library_row.id)
    elif category == "misc":
        q = q.filter(StockItem.library_misc_id == library_row.id)
    else:
        return None
    row = q.order_by(StockItem.id.asc()).first()
    return row.id if row else None


# None of the four builders below copies Brewfather's per-ingredient
# ``inventory`` onto the recipe row. That field is not a stock level the app
# can use (it goes negative: -168.6 on a hop on live), and stock lives in the
# ledger that ``import_inventory`` fills from ``data.inventory``. GitHub #393.


def _build_recipe_fermentables(
    session: Session,
    recipe: Recipes,
    bf_list: Iterable[Dict[str, Any]],
    library_lookup: Dict[str, Dict[str, Any]],
) -> None:
    for bf in bf_list or []:
        recipe.fermentables.append(
            RecipeFermentable(
                stock_item_id=_lookup_stock_item(
                    session, library_lookup, bf.get("_parent")
                ),
                name=_as_str(bf.get("name")),
                type=_as_str(bf.get("type")),
                yield_=_as_float(bf.get("potentialPercentage")),
                # SRM with its decimals: ``_as_int`` made a 1.6 SRM pale malt 1 (#558).
                color=_as_float(bf.get("color")),
                color_source=colour_source_for(
                    _as_float(bf.get("color")), COLOUR_SOURCE_BREWFATHER
                ),
                origin=_as_str(bf.get("origin")),
                supplier=_as_str(bf.get("supplier")),
                notes=_as_str(bf.get("notes")),
                potential=_as_float(bf.get("potential")),
                amount=_as_float(bf.get("amount")),
                cost_per_unit=_as_price(bf.get("costPerAmount"), 10, 4),
                manufacturing_date=_ms_to_date(bf.get("manufacturingDate")),
                expiry_date=_ms_to_date(bf.get("bestBeforeDate")),
                exclude_from_total=_as_bool(bf.get("excluded")),
                not_fermentable=_as_bool(bf.get("notFermentable")),
                substitutes=_as_str(bf.get("substitutes")),
                used_in=_as_str(bf.get("usedIn")),
                stage=_as_str(bf.get("use")),
                duration=_as_int(bf.get("time")),
                add_after_boil=_as_bool(bf.get("addAfterBoil")),
                coarse_fine_diff=_as_float(bf.get("coarseFineDiff")),
                moisture=_as_float(bf.get("moisture")),
                diastatic_power=_as_float(bf.get("diastaticPower")),
                protein=_as_float(bf.get("protein")),
                max_in_batch=_as_float(bf.get("maxInBatch")),
                display_amount=_as_str(bf.get("displayAmount")),
            )
        )


def _build_recipe_hops(
    session: Session,
    recipe: Recipes,
    bf_list: Iterable[Dict[str, Any]],
    library_lookup: Dict[str, Dict[str, Any]],
) -> None:
    for bf in bf_list or []:
        recipe.hops.append(
            RecipeHop(
                stock_item_id=_lookup_stock_item(
                    session, library_lookup, bf.get("_parent")
                ),
                name=_as_str(bf.get("name")),
                origin=_as_str(bf.get("origin")),
                alpha=_as_float(bf.get("alpha")),
                type=_as_str(bf.get("usage")),
                form=_as_str(bf.get("type")),
                beta=_as_float(bf.get("beta")),
                hsi=_as_float(bf.get("hsi")),
                amount=_as_float(bf.get("amount")),
                use=_as_str(bf.get("use")),
                # A float column since 0090_rounding_leftovers (#622);
                # ``duration`` below is still whole minutes.
                time=_as_float(bf.get("time")),
                notes=_as_str(bf.get("notes")),
                stage=_as_str(bf.get("use")),
                duration=_as_int(bf.get("time")),
                display_amount=_as_str(bf.get("displayAmount")),
                substitutes=_as_str(bf.get("substitutes")),
                humulene=_as_float(bf.get("humulene")),
                caryophyllene=_as_float(bf.get("caryophyllene")),
                cohumulone=_as_float(bf.get("cohumulone")),
                myrcene=_as_float(bf.get("myrcene")),
            )
        )


def _build_recipe_yeasts(
    session: Session,
    recipe: Recipes,
    bf_list: Iterable[Dict[str, Any]],
    library_lookup: Dict[str, Dict[str, Any]],
) -> None:
    for bf in bf_list or []:
        recipe.yeasts.append(
            RecipeYeast(
                stock_item_id=_lookup_stock_item(
                    session, library_lookup, bf.get("_parent")
                ),
                name=_as_str(bf.get("name")),
                type=_as_str(bf.get("type")),
                form=_as_str(bf.get("form")),
                amount=_as_float(bf.get("amount")),
                amount_is_weight=False,
                laboratory=_as_str(bf.get("laboratory")),
                product_id=_as_str(bf.get("productId")),
                min_temperature=_as_float(bf.get("minTemp")),
                max_temperature=_as_float(bf.get("maxTemp")),
                flocculation=_as_str(bf.get("flocculation")),
                attenuation=_as_float(bf.get("attenuation")),
                notes=_as_str(bf.get("description")),
                display_amount=_as_str(bf.get("displayAmount")),
            )
        )


def _build_recipe_miscs(
    session: Session,
    recipe: Recipes,
    bf_list: Iterable[Dict[str, Any]],
    library_lookup: Dict[str, Dict[str, Any]],
) -> None:
    for bf in bf_list or []:
        recipe.miscs.append(
            RecipeMisc(
                stock_item_id=_lookup_stock_item(
                    session, library_lookup, bf.get("_parent")
                ),
                name=_as_str(bf.get("name")),
                type=_as_str(bf.get("type")),
                use=_as_str(bf.get("use")),
                amount_is_weight=False,
                use_for=_as_str(bf.get("useFor")),
                notes=_as_str(bf.get("notes")),
                amount=_as_float(bf.get("amount")),
                time=_as_float(bf.get("time")),
                display_amount=_as_str(bf.get("displayAmount")),
                stage=_as_str(bf.get("use")),
                duration=_as_int(bf.get("time")),
            )
        )


# ---------------------------------------------------------------------------
# Embedded per-recipe profiles
#
# A profile this creates belongs to whoever uploaded the export (#447), the
# same account its recipe is recorded against (#444) -- which is why the
# builders that have the recipe read ``recipe.owner_id`` rather than take a
# second copy of it. A profile that already existed and is reused keeps its
# own owner.
# ---------------------------------------------------------------------------


def _build_equipment_for_recipe(
    session: Session, recipe: Recipes, bf_equip: Optional[Dict[str, Any]]
) -> Optional[EquipmentProfiles]:
    if not bf_equip:
        return None
    ep = _get_or_create_equipment_profile(session, bf_equip, recipe.owner_id)
    # Point the recipe at the shared profile (#451). This used to be
    # `recipe.equipment_profiles.append(ep)`, i.e. the profile joined the
    # recipe -- which is how a library table ended up owned by one recipe and
    # copied for the next.
    recipe.equipment_id = ep.id
    return ep


def _build_mash_for_recipe(
    session: Session, recipe: Recipes, bf_mash: Optional[Dict[str, Any]]
) -> Optional[MashProfiles]:
    if not bf_mash:
        return None
    mp = _get_or_create_mash_profile(session, bf_mash, recipe.owner_id)
    return mp


def _build_fermentation_for_recipe(
    session: Session,
    bf_ferm: Optional[Dict[str, Any]],
    owner_id: Optional[int] = None,
) -> Optional[FermentationProfiles]:
    if not bf_ferm:
        return None
    fp = _get_or_create_fermentation_profile(session, bf_ferm, owner_id)
    return fp


def _build_water_for_recipe(
    recipe: Recipes, bf_water: Optional[Dict[str, Any]]
) -> None:
    """BF recipe.water has nested .source and .target full profiles."""
    if not bf_water:
        return
    for key, profile_type in (("source", "source"), ("target", "target")):
        nested = bf_water.get(key)
        if not nested:
            continue
        recipe.water_profiles.append(
            WaterProfiles(
                name=_as_str(nested.get("name")) or f"{profile_type.title()} water",
                description=_as_str(nested.get("description")),
                profile_type=profile_type,
                calcium=_as_float(nested.get("calcium")) or 0,
                magnesium=_as_float(nested.get("magnesium")) or 0,
                sodium=_as_float(nested.get("sodium")) or 0,
                chloride=_as_float(nested.get("chloride")) or 0,
                sulfate=_as_float(nested.get("sulfate")) or 0,
                bicarbonate=_as_float(nested.get("bicarbonate")) or 0,
                ph=_as_float(nested.get("ph")),
                total_alkalinity=_as_float(nested.get("alkalinity")),
                residual_alkalinity=_as_float(nested.get("residualAlkalinity")),
                is_default=False,
                is_custom=True,
                owner_id=recipe.owner_id,
            )
        )


def _build_style_profile_for_recipe(
    recipe: Recipes, bf_style: Optional[Dict[str, Any]]
) -> None:
    """Legacy per-recipe Styles snapshot — all fields stored as strings."""
    if not bf_style:
        return

    def s(v: Any) -> Optional[str]:
        return None if v is None else str(v)

    recipe.style_profile = Styles(
        name=_as_str(bf_style.get("name")),
        category=_as_str(bf_style.get("category")),
        category_number=_as_int(bf_style.get("categoryNumber")),
        style_letter=_as_str(bf_style.get("styleLetter")),
        style_guide=_as_str(bf_style.get("styleGuide")),
        type=_as_str(bf_style.get("type")),
        og_min=s(bf_style.get("ogMin")),
        og_max=s(bf_style.get("ogMax")),
        fg_min=s(bf_style.get("fgMin")),
        fg_max=s(bf_style.get("fgMax")),
        ibu_min=s(bf_style.get("ibuMin")),
        ibu_max=s(bf_style.get("ibuMax")),
        color_min=s(bf_style.get("colorMin") or bf_style.get("srmMin")),
        color_max=s(bf_style.get("colorMax") or bf_style.get("srmMax")),
        carb_min=s(bf_style.get("carbMin")),
        carb_max=s(bf_style.get("carbMax")),
        abv_min=s(bf_style.get("abvMin")),
        abv_max=s(bf_style.get("abvMax")),
    )


# ---------------------------------------------------------------------------
# Recipes (top-level)
# ---------------------------------------------------------------------------


def _build_recipe_row(
    session: Session,
    bf_recipe: Dict[str, Any],
    *,
    is_batch_snapshot: bool,
    origin_recipe_id: Optional[int],
    library_lookup: Dict[str, Dict[str, Any]],
    style_resolver: BeerStyleResolver,
    owner_id: Optional[int] = None,
) -> Recipes:
    style_row = style_resolver.resolve(bf_recipe.get("style"))
    recipe = Recipes(
        name=_as_str(bf_recipe.get("name")) or "Unnamed recipe",
        is_batch=is_batch_snapshot,
        origin_recipe_id=origin_recipe_id,
        # Whoever uploaded the export owns what it creates (#444). Note this
        # is not ``brewer`` just below, which keeps Brewfather's ``author``.
        owner_id=owner_id,
        version=_as_int(bf_recipe.get("_versionNumber")) or 1,
        type=_as_str(bf_recipe.get("type")),
        brewer=_as_str(bf_recipe.get("author")),
        batch_size=_as_float(bf_recipe.get("batchSize")),
        boil_size=_as_float(bf_recipe.get("boilSize")),
        boil_time=_as_int(bf_recipe.get("boilTime")),
        efficiency=_as_float(bf_recipe.get("efficiency")),
        notes=_as_str(bf_recipe.get("notes")),
        og=_as_float(bf_recipe.get("og")),
        fg=_as_float(bf_recipe.get("fg")),
        primary_temp=_as_float(bf_recipe.get("primaryTemp")),
        est_og=_as_float(bf_recipe.get("og")),
        est_fg=_as_float(bf_recipe.get("fgEstimated") or bf_recipe.get("fg")),
        est_color=_as_float(bf_recipe.get("color")),
        est_color_source=colour_source_for(
            _as_float(bf_recipe.get("color")), COLOUR_SOURCE_BREWFATHER
        ),
        ibu=_as_float(bf_recipe.get("ibu")),
        ibu_method=_as_str(bf_recipe.get("ibuFormula")),
        est_abv=_as_float(bf_recipe.get("abv")),
        abv=_as_float(bf_recipe.get("abv")),
        style_id=style_row.id if style_row else None,
        image_url=_image_url(bf_recipe.get("img")),
    )
    session.add(recipe)
    session.flush()

    # Child entities
    _build_recipe_fermentables(
        session, recipe, bf_recipe.get("fermentables") or [], library_lookup
    )
    _build_recipe_hops(session, recipe, bf_recipe.get("hops") or [], library_lookup)
    _build_recipe_yeasts(session, recipe, bf_recipe.get("yeasts") or [], library_lookup)
    _build_recipe_miscs(session, recipe, bf_recipe.get("miscs") or [], library_lookup)

    _build_equipment_for_recipe(session, recipe, bf_recipe.get("equipment"))
    _build_mash_for_recipe(session, recipe, bf_recipe.get("mash"))
    _build_fermentation_for_recipe(
        session, bf_recipe.get("fermentation"), recipe.owner_id
    )
    _build_water_for_recipe(recipe, bf_recipe.get("water"))
    _build_style_profile_for_recipe(recipe, bf_recipe.get("style"))

    session.flush()
    return recipe


def import_recipes(
    session: Session,
    bf_data: Dict[str, Any],
    library_lookup: Dict[str, Dict[str, Any]],
    style_resolver: BeerStyleResolver,
    stats: ImportStats,
    owner_id: Optional[int] = None,
) -> Dict[str, Recipes]:
    """
    Builds top-level Recipes (is_batch=False).  Returns a map BF_id → Recipes
    so batch imports can wire `origin_recipe_id`.

    The name rule every other recipe write follows (#545, #552): a recipe
    whose name another recipe already has -- in this install, or earlier in
    the same export -- is not imported, and ``stats.skipped`` says so in the
    BeerXML import's words. The import has no update semantics to keep: it
    never matches an existing recipe (by name or by Brewfather ``_id``), it
    always writes a new row, so a same-name recipe was only ever a duplicate.
    A batch whose recipe was skipped still imports, with no
    ``origin_recipe_id``, as a batch whose recipe is not in the export always
    has. The batches' own snapshots are not checked: a snapshot carries its
    recipe's name by design.
    """
    out: Dict[str, Recipes] = {}
    for bf in bf_data.get("recipes", []) or []:
        name = _as_str(bf.get("name")) or "Unnamed recipe"
        try:
            ensure_name_free(session, name)
        except DuplicateRecipeName as exc:
            stats.skipped.append(f"Failed to import recipe '{name}': {exc.detail}")
            continue
        recipe = _build_recipe_row(
            session,
            bf,
            is_batch_snapshot=False,
            origin_recipe_id=None,
            library_lookup=library_lookup,
            style_resolver=style_resolver,
            owner_id=owner_id,
        )
        stats.recipes += 1
        if bf.get("_id"):
            out[bf["_id"]] = recipe
    return out


# ---------------------------------------------------------------------------
# Batches
# ---------------------------------------------------------------------------


_BATCH_STATUS_MAP = {
    "planning": BatchStatus.PLANNING.value,
    "brewing": BatchStatus.BREWING.value,
    "fermenting": BatchStatus.FERMENTING.value,
    "conditioning": BatchStatus.CONDITIONING.value,
    # Packaging is the step into conditioning (2.3.0), not a phase.
    "packaging": BatchStatus.CONDITIONING.value,
    "completed": BatchStatus.COMPLETE.value,
    "complete": BatchStatus.COMPLETE.value,
    "archived": BatchStatus.ARCHIVED.value,
}


def _map_status(bf_status: Any) -> str:
    s = _as_str(bf_status)
    if not s:
        return BatchStatus.PLANNING.value
    return _BATCH_STATUS_MAP.get(s.casefold(), BatchStatus.PLANNING.value)


def _note_text(value: Any) -> Optional[str]:
    """A note worth storing: a string with something in it, else ``None``."""
    if not isinstance(value, str):
        return None
    return value.strip() or None


def _taste_rating(value: Any) -> Optional[int]:
    """Brewfather's ``tasteRating`` as a 1-100 rating, else ``None``.

    0 cannot be told apart from "never rated" (``ck_batches_taste_rating``),
    and a bool is not a rating.
    """
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        rating = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        return None
    if rating < TASTE_RATING_MIN or rating > TASTE_RATING_MAX:
        return None
    return rating


def _notes_values(notes: Dict[str, Any]) -> Dict[str, Any]:
    """``notes`` / ``taste_notes`` / ``taste_rating`` for a new batch (#656).

    The rules the one-time ``0068`` (taste) and ``0070`` (batch notes)
    backfills used on the batches imported before; a column with no value
    is left out.
    """
    values: Dict[str, Any] = {}
    batch_notes = _note_text(notes.get("batchNotes"))
    if batch_notes is not None:
        values["notes"] = batch_notes
    taste_notes = _note_text(notes.get("tasteNotes"))
    if taste_notes is not None:
        values["taste_notes"] = taste_notes
    rating = _taste_rating(notes.get("tasteRating"))
    if rating is not None:
        values["taste_rating"] = rating
    return values


def _record_batch_usage(
    session: Session,
    batch: Batches,
    bf_list: Iterable[Dict[str, Any]],
    inventory_type: str,
    library_lookup: Dict[str, Dict[str, Any]],
    stats: ImportStats,
) -> None:
    """Create BatchIngredient + optional 'use' StockTransaction rows."""
    for bf in bf_list or []:
        qty = _as_float(bf.get("removedAmount")) or _as_float(bf.get("amount"))
        unit = _as_str(bf.get("inventoryUnit")) or _as_str(bf.get("removedUnit"))
        if unit is None:
            unit = _CATEGORY_TO_UNIT.get(inventory_type, "g")
        if qty is None:
            continue

        stock_id = _lookup_stock_item(session, library_lookup, bf.get("_parent"))

        session.add(
            BatchIngredient(
                batch_id=batch.id,
                inventory_item_id=stock_id or 0,
                inventory_item_type=inventory_type,
                quantity_used=qty,
                unit=unit,
            )
        )
        stats.batch_ingredients += 1

        if stock_id and bf.get("removedFromInventory"):
            session.add(
                StockTransaction(
                    stock_item_id=stock_id,
                    transaction_type="use",
                    quantity=-abs(qty),
                    unit=unit,
                    batch_id=batch.id,
                    notes=f"Consumed by batch #{batch.batch_number} ({batch.batch_name})",
                    created_by="brewfather_importer",
                )
            )
            stats.stock_transactions += 1


def _utc_instant(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _batch_fallback_key(
    name: Optional[str], number: Optional[int], brewed: Optional[datetime]
) -> Optional[Tuple[str, int, datetime]]:
    brewed = _utc_instant(brewed)
    if not name or brewed is None:
        return None
    return (name, number or 0, brewed)


class _ImportedBatches:
    """Batches an earlier Brewfather import created (#566).

    Recognised by the Brewfather ``_id`` the importer has stored in
    ``brewfather_data.brewfather_id`` since it was written. A batch in the file
    with no ``_id`` -- Brewfather always sends one, so this is a hand-edited
    file -- falls back to name + number + brew date, compared only against
    batches that came from Brewfather (``brewfather_data`` set) and only when
    the file states a date: without one the batch is dated "now" and could
    never match anyway.
    """

    def __init__(self, session: Session) -> None:
        self.by_id: Dict[str, int] = {}
        self.by_key: Dict[Tuple[str, int, datetime], int] = {}
        rows = session.query(
            Batches.id,
            Batches.brewfather_data,
            Batches.batch_name,
            Batches.batch_number,
            Batches.brew_date,
        ).order_by(Batches.id.asc())
        for batch_id, data, name, number, brewed in rows:
            if not isinstance(data, dict):
                continue
            self.add(
                batch_id, _as_str(data.get("brewfather_id")), name, number, brewed
            )

    def add(
        self,
        batch_id: int,
        bf_id: Optional[str],
        name: Optional[str],
        number: Optional[int],
        brewed: Optional[datetime],
    ) -> None:
        if bf_id:
            self.by_id.setdefault(bf_id, batch_id)
        key = _batch_fallback_key(name, number, brewed)
        if key is not None:
            self.by_key.setdefault(key, batch_id)

    def find(self, bf: Dict[str, Any], name: str, number: int) -> Optional[int]:
        bf_id = _as_str(bf.get("_id"))
        if bf_id:
            return self.by_id.get(bf_id)
        brewed = _ms_to_datetime(bf.get("brewDate")) or _ms_to_datetime(
            bf.get("_created")
        )
        key = _batch_fallback_key(name, number, brewed)
        return self.by_key.get(key) if key is not None else None


def import_batches(
    session: Session,
    bf_data: Dict[str, Any],
    recipes_by_bf_id: Dict[str, Recipes],
    library_lookup: Dict[str, Dict[str, Any]],
    style_resolver: BeerStyleResolver,
    stats: ImportStats,
    owner_id: Optional[int] = None,
) -> None:
    imported = _ImportedBatches(session)
    for bf in bf_data.get("batches", []) or []:
        bf_recipe = bf.get("recipe") or {}
        parent_bf_id = bf_recipe.get("_id")
        parent_recipe = recipes_by_bf_id.get(parent_bf_id) if parent_bf_id else None

        batch_name = (
            _as_str(bf.get("name")) or _as_str(bf_recipe.get("name")) or "Batch"
        )
        batch_number = _as_int(bf.get("batchNo")) or 0

        # A batch already imported is skipped whole: its snapshot recipe, yeast
        # rows, ingredient lines and the 'use' transactions that would take
        # its ingredients out of stock a second time (#566).
        if imported.find(bf, batch_name, batch_number) is not None:
            stats.skipped.append(
                f"Batch #{batch_number} '{batch_name}' is already imported; "
                "left unchanged"
            )
            continue

        snapshot = _build_recipe_row(
            session,
            bf_recipe,
            is_batch_snapshot=True,
            origin_recipe_id=parent_recipe.id if parent_recipe else None,
            library_lookup=library_lookup,
            style_resolver=style_resolver,
            owner_id=owner_id,
        )
        stats.snapshot_recipes += 1

        batch_size = (
            _as_float(bf.get("measuredBatchSize"))
            or _as_float(bf_recipe.get("batchSize"))
            or 0.0
        )
        brew_date = (
            _ms_to_datetime(bf.get("brewDate"))
            or _ms_to_datetime(bf.get("_created"))
            or utc_now()
        )
        brewer = _as_str(bf.get("brewer")) or _as_str(bf_recipe.get("author")) or ""

        brewfather_data = {
            "measurements": bf.get("measurements") or [],
            "events": bf.get("events") or [],
            "devices": bf.get("devices") or [],
            "boilSteps": bf.get("boilSteps") or [],
            "estimated": {
                "og": bf.get("estimatedOg"),
                "fg": bf.get("estimatedFg"),
                "ibu": bf.get("estimatedIbu"),
                "color": bf.get("estimatedColor"),
                "abv": bf_recipe.get("abv"),
            },
            "measured": {
                k: bf.get(k)
                for k in (
                    "measuredOg",
                    "measuredFg",
                    "measuredAbv",
                    "measuredEfficiency",
                    "measuredMashEfficiency",
                    "measuredKettleEfficiency",
                    "measuredPreBoilGravity",
                    "measuredPostBoilGravity",
                    "measuredBatchSize",
                    "measuredBoilSize",
                    "measuredBottlingSize",
                    "measuredBottlingTemp",
                    "measuredFermenterTopUp",
                    "measuredMashPh",
                    "measuredAttenuation",
                    "measuredConversionEfficiency",
                )
                if bf.get(k) is not None
            },
            "notes": {
                "batchNotes": bf.get("batchNotes"),
                "tasteNotes": bf.get("tasteNotes"),
                "tasteRating": bf.get("tasteRating"),
            },
            "bottlingDate": bf.get("bottlingDate"),
            "fermentationStartDate": bf.get("fermentationStartDate"),
            "carbonation": {
                "type": bf.get("carbonationType"),
                "force": bf.get("carbonationForce"),
            },
            "brewfather_id": bf.get("_id"),
        }
        status = _map_status(bf.get("status"))

        batch = Batches(
            batch_name=batch_name,
            batch_number=batch_number,
            batch_size=batch_size,
            status=status,
            brewer=brewer,
            brew_date=brew_date,
            owner_id=owner_id,
            recipe_id=snapshot.id,
            equipment_id=snapshot.equipment_id,
            mash_profile_id=_build_mash_for_recipe(
                session, snapshot, bf_recipe.get("mash")
            ).id
            if bf_recipe.get("mash")
            else None,
            fermentation_profile_id=_build_fermentation_for_recipe(
                session, bf_recipe.get("fermentation"), owner_id
            ).id
            if bf_recipe.get("fermentation")
            else None,
            source_water_profile_id=next(
                (
                    wp.id
                    for wp in snapshot.water_profiles
                    if wp.profile_type == "source"
                ),
                None,
            ),
            target_water_profile_id=next(
                (
                    wp.id
                    for wp in snapshot.water_profiles
                    if wp.profile_type == "target"
                ),
                None,
            ),
            # Brewfather batch metadata goes in its own column. yeast_calc_settings
            # is intentionally left unset (SQL NULL) so the frontend yeast
            # calculator starts from defaults and persists real settings on first
            # save, rather than being pre-filled with non-calculator data.
            brewfather_data=brewfather_data,
            # The packaging record -- bottlingDate, carbonation type, the
            # measured gravities -- in the packaging columns, as the 0065
            # backfill wrote it for the batches imported before (#656).
            **packaging_values(brewfather_data, status),
            # The batch notes and the tasting record, as 0068 and 0070 wrote
            # them for the batches imported before.
            **_notes_values(brewfather_data["notes"]),
        )
        session.add(batch)
        session.flush()
        # Brewfather has no date for its tasting, so neither has ours.
        tasting_service.adopt_columns(session, batch)
        stats.batches += 1
        # The same batch twice in one file is one batch, too.
        imported.add(
            batch.id, _as_str(bf.get("_id")), batch_name, batch_number, brew_date
        )

        # The batch's own ingredient rows, all four kinds, as ``create_batch``
        # writes them for a batch made in the app: the planning card, the
        # brew-day workflow and consumption read these. Until #598 only the
        # yeasts were copied. They come from the batch's snapshot, which is
        # Brewfather's recipe as brewed. They are written only here, with
        # the batch, so importing the same export again (which makes or
        # skips whole batches) never adds rows to a batch already imported.
        copy_ingredients_to_batch(session, snapshot, batch.id)

        _record_batch_usage(
            session,
            batch,
            bf.get("batchFermentables") or [],
            "fermentable",
            library_lookup,
            stats,
        )
        _record_batch_usage(
            session, batch, bf.get("batchHops") or [], "hop", library_lookup, stats
        )
        _record_batch_usage(
            session, batch, bf.get("batchYeasts") or [], "yeast", library_lookup, stats
        )
        _record_batch_usage(
            session, batch, bf.get("batchMiscs") or [], "misc", library_lookup, stats
        )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def import_brewfather_export(
    session: Session,
    payload: Dict[str, Any],
    owner_id: Optional[int] = None,
) -> ImportStats:
    """
    Top-level entrypoint. Caller owns the transaction (commit on success).
    Expects the full Brewfather export JSON (dict with `data` key).

    ``owner_id`` is the account every imported recipe and batch is recorded
    against (#444), and every equipment, mash, water and fermentation profile
    the import *creates* (#447; one it reuses keeps its owner). It defaults
    to ``None`` -- unowned -- because this module is also reachable from
    scripts and tests that have no signed-in user; the endpoint passes the
    caller's id.
    """
    if payload.get("_type") != "Brewfather_Export_User_1":
        # Non-fatal — just a sanity warning, keep going.
        pass

    bf_data = payload.get("data") or {}
    stats = ImportStats()

    library_lookup = import_inventory(session, bf_data, stats)
    style_resolver = BeerStyleResolver(session)
    recipes_by_bf_id = import_recipes(
        session, bf_data, library_lookup, style_resolver, stats, owner_id=owner_id
    )
    import_batches(
        session,
        bf_data,
        recipes_by_bf_id,
        library_lookup,
        style_resolver,
        stats,
        owner_id=owner_id,
    )

    stats.beer_styles = len(style_resolver._style_cache)
    return stats
