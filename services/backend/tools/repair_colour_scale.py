"""Put existing malt and recipe colours back on the scale their column says (#558).

#557 (#427) fixed the writers; rows already in the database were left as they
were. ``0092_colour_source`` gave every colour a marker saying who wrote it,
from then on. This decides, for the rows written before that, which ones are
on the wrong scale, converts the ones the database itself can show are, and
lists the rest without changing them.

Run it inside the app container. It needs only the database the app is
already configured for. **It is a dry run unless given ``--apply``**::

    docker exec hoppybrew-app python -m tools.repair_colour_scale
    docker exec hoppybrew-app python -m tools.repair_colour_scale --apply

The dry run reads, prints every row it would change (before -> after) and the
rows it leaves alone with the reason, and writes nothing. ``--apply`` makes
exactly those changes in one transaction. Take a database dump first.
A second ``--apply`` finds nothing to do: every row it changes is either
repaired by value (the library) or gets a marker, and only unmarked rows are
looked at.

**1. Brewfather library fermentables** (``library_fermentables``). The
Brewfather importer wrote Brewfather's ``color`` (SRM) into
``color_ebc_min``/``_max``, and that number divided by 1.97 into
``color_srm_min``/``_max``. The repair moves the SRM into the SRM columns and
writes SRM x 1.97 into the EBC columns, rounded to two places -- exactly what
the importer writes since #557. Nothing else on the row changes; ``updated_at``
is kept, because nobody edited the malt.

Which rows: a library fermentable whose ``aliases`` holds a
``{"brewfather_id": ...}`` entry (the importer's mark, the same one #572's
re-import recognises). Whether one is still wrong is read from the row itself:
Brewfather sends each malt's Lovibond beside its SRM, and the importer kept it
in ``color_lovibond``. A wrong row has the SRM that Lovibond stands for in its
*EBC* columns; a repaired one (or one imported after #557) has it in its SRM
columns. A row that cannot be read that way -- no Lovibond, min and max
differing, a pair that is not SRM and EBC of one colour, a malt too pale for
the two readings to differ by more than the Lovibond's rounding -- is listed
as unclear and left alone.

**2. BeerXML recipe fermentables** (``recipe_fermentables`` with ``version``
set -- only the BeerXML importer writes it -- and no ``color_source``). Before
#557 they got the file's ``COLOR`` as it came, which is Lovibond (SRM for a
liquid extract). Since #557 they get SRM. A row is **converted**
(``color`` <- SRM of that Lovibond, ``color_source`` = ``beerxml-repaired``)
when one of these shows it holds the Lovibond:

* its ``display_color`` (the file's own text, "60 L", "80.5 SRM", "158 EBC")
  names a colour whose Lovibond the stored number is, and whose SRM it is not;
* or, with no such text, its recipe was added before #557 reached ``main``
  (``FIXED_IN_MAIN_AT``; live deploys from ``main``), or has no
  ``created_at`` (added before 0081, 8 Dec 2026) -- for a batch's snapshot, the
  recipe it was copied from, when that still has the same row.

It is **marked only** (``color_source`` = ``beerxml``, number unchanged) when
its ``display_color`` shows SRM, or when the conversion would not change it (a
liquid extract, or no colour). It is **unclear** (left alone, listed) when the
two disagree, when ``display_color`` fits neither reading, or when it was added
after #557 reached ``main`` with nothing in the row to say which scale.

**3. Their batch copies** (``inventory_fermentables`` of a batch whose recipe
is one of those). A copy with no marker follows its recipe row -- same name,
same number -- and is converted or marked with it. A copy whose number is not
its recipe row's, or whose recipe row is unclear, is listed.

**4. Recipe colours typed into the new-recipe form** (``recipes.est_color``,
no ``est_color_source``). The form's box has always been labelled EBC, and
until #557 the number went into ``est_color`` (SRM) unconverted. The form is
recognised by what it sent: until 21 Oct 2026 it sent ``est_og``, ``est_fg``,
``est_abv`` 0 and ``ibu_method`` "" (boxes it did not have), and since then it
sends none of the four and no ingredients. A recipe with that shape, added
before #557 reached ``main``, is **converted** (``est_color`` <- EBC / 1.97,
``est_color_source`` = ``entered-repaired``) -- unless its grain bill (Morey,
from the stored malts) says the number is SRM after all. A recipe with the
four empty but ingredients the form never sends, or added after #557, is
listed. A recipe with BeerXML malts is the BeerXML importer's (its
``EST_COLOR`` is SRM) and is not looked at; nor is one with ``est_color`` 0.

**Pinning a listed row.** For a row the run lists as unclear and a person has
decided about, ``--lovibond ROW=NUMBER`` says recipe fermentable ``ROW`` holds
Lovibond, and ``--ebc RECIPE=NUMBER`` says recipe ``RECIPE``'s ``est_color``
is EBC. Either is applied only while the row still holds ``NUMBER`` and has no
marker, so a pin cannot convert a row twice. Batch copies follow a pinned
recipe fermentable as in 3.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import update

import Database.Models as models
from database import get_session_local
from modules.colour import (
    COLOUR_SOURCE_BEERXML,
    COLOUR_SOURCE_BEERXML_REPAIRED,
    COLOUR_SOURCE_ENTERED_REPAIRED,
    beerxml_fermentable_colour_unit,
    ebc_to_srm,
    grist_colour_srm,
    lovibond_to_srm,
    malt_colour_units,
    same_colour,
    srm_to_ebc,
    srm_to_lovibond,
    to_stored_malt_colour,
)


#: How far a stored SRM may sit from the SRM its Lovibond stands for and still
#: be that colour. Brewfather rounds Lovibond to one decimal (+-0.05 degL, so
#: +-0.07 SRM); the rest is headroom for the importer's two-place rounding.
SRM_TOLERANCE = 0.1
SRM_TOLERANCE_RELATIVE = 0.02

#: The importer stored ``round(ebc / 1.97, 2)`` beside the EBC, and stores
#: ``round(srm * 1.97, 2)`` since #557; the pair agrees to this much either way.
PAIR_TOLERANCE = 0.011


# --------------------------------------------------------------------------- #
# Brewfather library fermentables
# --------------------------------------------------------------------------- #

WRONG = "wrong"
RIGHT = "right"
UNCLEAR = "unclear"
NO_COLOUR = "no colour"


@dataclass
class LibraryVerdict:
    row: Any
    state: str
    reason: str = ""
    ebc: Optional[float] = None
    srm: Optional[float] = None


def brewfather_ids(aliases: Any) -> List[str]:
    """The Brewfather ``_id``s the importer recorded in a row's ``aliases``."""
    if isinstance(aliases, str):
        try:
            aliases = json.loads(aliases)
        except ValueError:
            return []
    if not isinstance(aliases, list):
        return []
    return [
        str(entry["brewfather_id"])
        for entry in aliases
        if isinstance(entry, dict) and entry.get("brewfather_id")
    ]


def _same(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None:
        return a is b
    return abs(float(a) - float(b)) < 1e-9


def _tolerance(srm: float) -> float:
    return SRM_TOLERANCE + SRM_TOLERANCE_RELATIVE * abs(srm)


def repaired_ebc(srm: float) -> float:
    """The EBC columns' value for ``srm``, as the importer writes it since #557."""
    return round(srm_to_ebc(srm), 2)


def judge_library_row(row: Any) -> LibraryVerdict:
    """Is this Brewfather library row's colour still on the old, wrong scale?"""
    ebc_min, ebc_max = row.color_ebc_min, row.color_ebc_max
    srm_min, srm_max = row.color_srm_min, row.color_srm_max

    if all(value is None for value in (ebc_min, ebc_max, srm_min, srm_max)):
        return LibraryVerdict(row, NO_COLOUR)
    if not _same(ebc_min, ebc_max) or not _same(srm_min, srm_max):
        return LibraryVerdict(
            row, UNCLEAR, "min and max differ (edited since the import?)"
        )
    if ebc_min is None or srm_min is None:
        return LibraryVerdict(row, UNCLEAR, "only one of EBC and SRM is set")

    ebc, srm = float(ebc_min), float(srm_min)
    if ebc == 0 and srm == 0:
        return LibraryVerdict(row, NO_COLOUR, ebc=ebc, srm=srm)
    if abs(srm - ebc_to_srm(ebc)) > PAIR_TOLERANCE:
        return LibraryVerdict(
            row, UNCLEAR, "EBC and SRM are not one colour on two scales",
            ebc=ebc, srm=srm,
        )

    lovibond = row.color_lovibond
    if lovibond is None or float(lovibond) <= 0:
        return LibraryVerdict(
            row, UNCLEAR, "no Lovibond to tell the scale by", ebc=ebc, srm=srm
        )

    expected = lovibond_to_srm(float(lovibond))
    tolerance = _tolerance(expected)
    # The two readings: the EBC columns hold the SRM (wrong), or the SRM
    # columns do (right). They are a factor 1.97 apart, so they can only be
    # told apart when that gap is wider than the Lovibond's own rounding.
    if abs(ebc - srm) <= 2 * tolerance:
        return LibraryVerdict(
            row, UNCLEAR, "too pale to tell the two scales apart", ebc=ebc, srm=srm
        )
    off_if_wrong = abs(ebc - expected)
    off_if_right = abs(srm - expected)
    if off_if_wrong <= tolerance and off_if_wrong < off_if_right:
        return LibraryVerdict(row, WRONG, ebc=ebc, srm=srm)
    if off_if_right <= tolerance and off_if_right < off_if_wrong:
        return LibraryVerdict(row, RIGHT, ebc=ebc, srm=srm)
    return LibraryVerdict(
        row,
        UNCLEAR,
        f"Lovibond {float(lovibond):g} ({expected:.2f} SRM) matches neither column",
        ebc=ebc,
        srm=srm,
    )


def brewfather_library_rows(db, *, for_update: bool = False) -> list:
    query = db.query(models.LibraryFermentable).order_by(models.LibraryFermentable.id)
    if for_update:
        query = query.with_for_update()
    return [row for row in query if brewfather_ids(row.aliases)]


def _fmt(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:g}"


def _print_library(verdicts: Sequence[LibraryVerdict]) -> None:
    print("Brewfather library fermentables (library_fermentables)")
    wrong = [v for v in verdicts if v.state == WRONG]
    for verdict in wrong:
        row = verdict.row
        print(f"  #{row.id} {row.name}  (Lovibond {_fmt(row.color_lovibond)})")
        print(
            f"      color_ebc_min/max  {_fmt(verdict.ebc)} -> "
            f"{_fmt(repaired_ebc(verdict.ebc))}"
        )
        print(f"      color_srm_min/max  {_fmt(verdict.srm)} -> {_fmt(verdict.ebc)}")
    counts = {state: 0 for state in (WRONG, RIGHT, UNCLEAR, NO_COLOUR)}
    for verdict in verdicts:
        counts[verdict.state] += 1
    print(
        f"  {counts[WRONG]} to repair, {counts[RIGHT]} already right, "
        f"{counts[NO_COLOUR]} without a colour, {counts[UNCLEAR]} unclear "
        f"(left alone), of {len(verdicts)} from Brewfather"
    )
    for verdict in verdicts:
        if verdict.state == UNCLEAR:
            row = verdict.row
            print(
                f"    unclear #{row.id} {row.name}: {verdict.reason} "
                f"(EBC {_fmt(row.color_ebc_min)}/{_fmt(row.color_ebc_max)}, "
                f"SRM {_fmt(row.color_srm_min)}/{_fmt(row.color_srm_max)}, "
                f"Lovibond {_fmt(row.color_lovibond)})"
            )


def repair_library(db, verdicts: Sequence[LibraryVerdict]) -> int:
    """Write the repair for every WRONG verdict. Does not commit."""
    table = models.LibraryFermentable
    changed = 0
    for verdict in verdicts:
        if verdict.state != WRONG:
            continue
        srm = verdict.ebc
        ebc = repaired_ebc(srm)
        db.execute(
            update(table)
            .where(table.id == verdict.row.id)
            .values(
                color_ebc_min=ebc,
                color_ebc_max=ebc,
                color_srm_min=srm,
                color_srm_max=srm,
                # Setting it to itself keeps the column's ``onupdate`` from
                # stamping a repair as somebody's edit.
                updated_at=table.updated_at,
            )
            .execution_options(synchronize_session=False)
        )
        changed += 1
    return changed


# --------------------------------------------------------------------------- #
# Recipe fermentables, their batch copies, typed recipe colours
# --------------------------------------------------------------------------- #

#: When #557 -- the BeerXML importer and the new-recipe form converting into
#: SRM -- was merged into ``main`` (PR #557, merge commit time). Live runs
#: ``main``, so a row written before this was written by the old code.
FIXED_IN_MAIN_AT = datetime(2026, 12, 12, 9, 13, 4, tzinfo=timezone.utc)

#: How far a stored number may sit from what ``display_color`` stands for and
#: still be that number: the INTEGER column rounded it to a whole number until
#: 0089 (0.5), the display text is rounded too, and a few per cent of headroom.
DISPLAY_TOLERANCE = 0.6
DISPLAY_TOLERANCE_RELATIVE = 0.03

#: How far a recipe colour may sit from its grain bill's Morey colour and still
#: be read as that scale. EBC and SRM are a factor 1.97 apart, so the two
#: windows (+-35 % each) never overlap; Brewfather's figures sit ~14 % from
#: Morey (#493), well inside.
GRAIN_BILL_RATIO = 1.35

CONVERT = "convert"
MARK = "mark"

_DISPLAY_RE = re.compile(
    r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(°\s*l|l|lovibond|srm|ebc)\b",
    re.IGNORECASE,
)
_DISPLAY_UNITS = {"l": "lovibond", "lovibond": "lovibond", "srm": "srm", "ebc": "ebc"}

#: A recipe whose shape is the new-recipe form's.
FORM_ZEROS = "sent est_og/est_fg/est_abv 0 and ibu_method '' like the form until 21 Oct 2026"
FORM_EMPTY = "no est_og/est_fg/est_abv/ibu_method and no ingredients, like the form since 21 Oct 2026"


@dataclass
class Verdict:
    """What to do with one colour: CONVERT, MARK or UNCLEAR, and why."""

    row: Any
    state: str
    reason: str
    old: Optional[float] = None
    new: Optional[float] = None
    source: Optional[str] = None
    recipe: Any = None


def parse_display_colour(text: Any) -> Optional[Tuple[float, str]]:
    """``(number, unit)`` from a BeerXML ``DISPLAY_COLOR`` such as "60.0 L"."""
    if not isinstance(text, str):
        return None
    match = _DISPLAY_RE.match(text)
    if not match:
        return None
    unit = re.sub(r"[°\s]", "", match.group(2).lower())
    return float(match.group(1).replace(",", ".")), _DISPLAY_UNITS[unit]


def display_reading(display_color: Any, stored: float) -> Optional[str]:
    """Which scale ``display_color`` says ``stored`` is on.

    ``"lovibond"``, ``"srm"``, ``"neither"`` (the text names a colour the
    number is on no scale of), or ``None``: no readable text, or a malt too
    pale for its Lovibond and its SRM to be told apart.
    """
    parsed = parse_display_colour(display_color)
    if parsed is None:
        return None
    units = malt_colour_units(*parsed)
    as_lovibond, as_srm = units["lovibond"], max(units["srm"], 0.0)
    tolerance = DISPLAY_TOLERANCE + DISPLAY_TOLERANCE_RELATIVE * max(as_lovibond, as_srm)
    if abs(as_lovibond - as_srm) <= 2 * tolerance:
        return None
    off_lovibond, off_srm = abs(stored - as_lovibond), abs(stored - as_srm)
    if off_lovibond <= tolerance and off_lovibond < off_srm:
        return "lovibond"
    if off_srm <= tolerance and off_srm < off_lovibond:
        return "srm"
    return "neither"


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def added_before_fix(recipe: Any) -> bool:
    """Added before #557 reached main, or before 0081 dated recipes (NULL)."""
    created = _aware(recipe.created_at)
    return created is None or created < FIXED_IN_MAIN_AT


def _when(value: Any) -> str:
    value = _aware(value)
    return value.isoformat(timespec="minutes") if value is not None else "not recorded"


def _added(recipe: Any) -> str:
    if recipe.created_at is None:
        return "added before 8 Dec 2026 (no created_at)"
    return f"added {_when(recipe.created_at)}"


def _name_key(name: Any) -> str:
    return (name or "").strip().lower()


def _num(value: Optional[float]) -> str:
    if value is None:
        return "-"
    return f"{round(float(value), 3):g}"


# --- 2. BeerXML recipe fermentables ---------------------------------------- #


def _old_origin(row, recipe, recipes, rows_by_recipe) -> Optional[Any]:
    """A snapshot's origin recipe, when it is old and still has the same row."""
    if not recipe.is_batch or recipe.origin_recipe_id is None:
        return None
    origin = recipes.get(recipe.origin_recipe_id)
    if origin is None or not added_before_fix(origin):
        return None
    if any(
        _name_key(other.name) == _name_key(row.name)
        and same_colour(other.color, row.color)
        for other in rows_by_recipe.get(origin.id, ())
    ):
        return origin
    return None


def _written_when(recipe, copied_from) -> str:
    if copied_from is not None:
        return f"copied from recipe #{copied_from.id}, {_added(copied_from)}"
    return f"its recipe was {_added(recipe)}"


def judge_beerxml_fermentable(row, recipe, *, copied_from=None) -> Verdict:
    """Is this BeerXML-imported malt's ``color`` the file's Lovibond?"""
    stored = float(row.color)
    converted = to_stored_malt_colour(stored, "lovibond")

    def verdict(state, reason):
        return Verdict(
            row, state, reason, old=stored,
            new=converted if state == CONVERT else stored,
            source=(
                COLOUR_SOURCE_BEERXML_REPAIRED if state == CONVERT
                else COLOUR_SOURCE_BEERXML if state == MARK else None
            ),
            recipe=recipe,
        )

    if beerxml_fermentable_colour_unit(row.type) == "srm":
        return verdict(MARK, "a liquid extract's COLOR is SRM already")
    if same_colour(converted, stored):
        return verdict(MARK, "no colour to convert")

    before = added_before_fix(recipe) or copied_from is not None
    when = _written_when(recipe, copied_from)
    reading = display_reading(row.display_color, stored)
    shown = f"display_color {row.display_color!r}"
    if reading == "lovibond":
        return verdict(CONVERT, f"{shown} is that number in Lovibond")
    if reading == "srm":
        if before:
            return verdict(
                UNCLEAR, f"{shown} says SRM, but {when}, before #557 reached main"
            )
        return verdict(MARK, f"{shown} is that number in SRM")
    if reading == "neither":
        return verdict(UNCLEAR, f"{shown} is neither Lovibond nor SRM of that number")
    if before:
        return verdict(CONVERT, f"{when}, before #557 reached main")
    return verdict(
        UNCLEAR,
        f"{when}, after #557 reached main, and nothing in the row says which scale",
    )


def beerxml_candidates(db, *, for_update: bool = False) -> list:
    query = (
        db.query(models.RecipeFermentable)
        .filter(
            models.RecipeFermentable.version.isnot(None),
            models.RecipeFermentable.color_source.is_(None),
            models.RecipeFermentable.color.isnot(None),
            # A row of no recipe is shown nowhere and has nothing to date it by.
            models.RecipeFermentable.recipe_id.isnot(None),
        )
        .order_by(models.RecipeFermentable.recipe_id, models.RecipeFermentable.id)
    )
    if for_update:
        query = query.with_for_update()
    return query.all()


def _recipes_by_id(db, ids: Iterable[int]) -> Dict[int, Any]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {
        r.id: r for r in db.query(models.Recipes).filter(models.Recipes.id.in_(ids))
    }


def judge_beerxml_fermentables(db, rows: Sequence[Any]) -> List[Verdict]:
    recipes = _recipes_by_id(db, (row.recipe_id for row in rows))
    recipes.update(
        _recipes_by_id(db, (r.origin_recipe_id for r in recipes.values()))
    )
    origin_ids = [r.origin_recipe_id for r in recipes.values() if r.origin_recipe_id]
    rows_by_recipe: Dict[int, list] = {}
    if origin_ids:
        for other in db.query(models.RecipeFermentable).filter(
            models.RecipeFermentable.recipe_id.in_(origin_ids)
        ):
            rows_by_recipe.setdefault(other.recipe_id, []).append(other)
    verdicts = []
    for row in rows:
        recipe = recipes[row.recipe_id]
        verdicts.append(
            judge_beerxml_fermentable(
                row,
                recipe,
                copied_from=_old_origin(row, recipe, recipes, rows_by_recipe),
            )
        )
    return verdicts


# --- 3. batch copies --------------------------------------------------------- #


def _already_decided(row) -> Verdict:
    """A recipe row a past run (or a pin) converted or marked, as its verdict."""
    current = float(row.color)
    if row.color_source == COLOUR_SOURCE_BEERXML_REPAIRED:
        return Verdict(
            row, CONVERT, "", old=srm_to_lovibond(current), new=current,
            source=COLOUR_SOURCE_BEERXML_REPAIRED,
        )
    return Verdict(row, MARK, "", old=current, new=current, source=COLOUR_SOURCE_BEERXML)


def judge_batch_copies(db, recipe_verdicts: Sequence[Verdict], *, for_update=False):
    """The unmarked batch rows that follow a recipe row judged in 2 (or pinned).

    A recipe row an earlier run already converted or marked counts too, so a
    batch row it left is still listed (and one a later pin decides follows).
    """
    by_recipe: Dict[int, List[Verdict]] = {}
    for verdict in recipe_verdicts:
        by_recipe.setdefault(verdict.row.recipe_id, []).append(verdict)
    query = (
        db.query(models.InventoryFermentable)
        .filter(
            models.InventoryFermentable.color_source.is_(None),
            models.InventoryFermentable.color.isnot(None),
            models.InventoryFermentable.batch_id.isnot(None),
        )
        .order_by(models.InventoryFermentable.batch_id, models.InventoryFermentable.id)
    )
    if for_update:
        query = query.with_for_update()
    rows = query.all()
    if not rows:
        return []
    batches = {
        b.id: b
        for b in db.query(models.Batches).filter(
            models.Batches.id.in_({row.batch_id for row in rows})
        )
    }
    recipe_ids = {b.recipe_id for b in batches.values() if b.recipe_id is not None}
    judged = {v.row.id for v in recipe_verdicts}
    if recipe_ids:
        for row in db.query(models.RecipeFermentable).filter(
            models.RecipeFermentable.recipe_id.in_(recipe_ids),
            models.RecipeFermentable.color_source.in_(
                (COLOUR_SOURCE_BEERXML, COLOUR_SOURCE_BEERXML_REPAIRED)
            ),
            models.RecipeFermentable.color.isnot(None),
        ):
            if row.id not in judged:
                by_recipe.setdefault(row.recipe_id, []).append(_already_decided(row))

    verdicts = []
    for row in rows:
        batch = batches.get(row.batch_id)
        if batch is None:
            continue
        named = [
            v for v in by_recipe.get(batch.recipe_id, ())
            if _name_key(v.row.name) == _name_key(row.name)
        ]
        if not named:
            continue  # not a copy of a row judged here
        same = [v for v in named if same_colour(v.old, row.color)]
        stored = float(row.color)
        if not same:
            verdicts.append(Verdict(
                row, UNCLEAR,
                "its colour is not its recipe row's ("
                + ", ".join(f"#{v.row.id}: {_num(v.old)}" for v in named) + ")",
                old=stored, recipe=batch,
            ))
            continue
        outcomes = {(v.state, v.new, v.source) for v in same}
        if len(outcomes) != 1:
            reason = "its recipe rows of that name and colour disagree"
        elif same[0].state == UNCLEAR:
            reason = "its recipe row #%d is unclear" % same[0].row.id
        else:
            reason = None
        if reason:
            verdicts.append(Verdict(row, UNCLEAR, reason, old=stored, recipe=batch))
            continue
        state, new, source = outcomes.pop()
        verdicts.append(Verdict(
            row, state, f"follows recipe row #{same[0].row.id}",
            old=stored, new=new, source=source, recipe=batch,
        ))
    return verdicts


# --- 4. typed recipe colours ------------------------------------------------- #


def form_shape(recipe, has_ingredients: bool) -> Optional[str]:
    """Which of the new-recipe form's two payloads this recipe looks like."""
    if (
        recipe.est_og == 0 and recipe.est_fg == 0 and recipe.est_abv == 0
        and recipe.ibu_method == ""
    ):
        return FORM_ZEROS
    if (
        recipe.est_og is None and recipe.est_fg is None and recipe.est_abv is None
        and recipe.ibu_method is None and not has_ingredients
    ):
        return FORM_EMPTY
    return None


def grain_bill_srm(recipe, fermentables: Sequence[Any]) -> Optional[float]:
    if not recipe.batch_size or float(recipe.batch_size) <= 0:
        return None
    grist = [
        (row.amount, row.color)
        for row in fermentables
        if row.amount is not None and row.color is not None
    ]
    try:
        return grist_colour_srm(grist, float(recipe.batch_size))
    except ValueError:
        return None


def grain_bill_reading(est_color: float, grain_srm: Optional[float]) -> Optional[str]:
    """``"ebc"``, ``"srm"`` or ``None``: what the grain bill says the number is."""
    if not grain_srm or grain_srm <= 0:
        return None
    limit = math.log(GRAIN_BILL_RATIO)
    if abs(math.log(est_color / grain_srm)) <= limit:
        return "srm"
    if abs(math.log(ebc_to_srm(est_color) / grain_srm)) <= limit:
        return "ebc"
    return None


def judge_typed_colour(recipe, fermentables, has_ingredients, origin=None) -> Optional[Verdict]:
    """``None`` when the recipe is not a candidate at all (not the form's)."""
    stored = float(recipe.est_color)
    converted = ebc_to_srm(stored)
    grain = grain_bill_srm(recipe, fermentables)
    grain_text = "" if grain is None else f"; grain bill {_num(grain)} SRM"

    def verdict(state, reason):
        return Verdict(
            recipe, state, reason + grain_text, old=stored,
            new=converted if state == CONVERT else stored,
            source=COLOUR_SOURCE_ENTERED_REPAIRED if state == CONVERT else None,
            recipe=recipe,
        )

    shape = form_shape(recipe, has_ingredients)
    if shape is None:
        if (
            recipe.est_og is None and recipe.est_fg is None and recipe.est_abv is None
            and recipe.ibu_method is None
        ):
            return verdict(
                UNCLEAR, "the form's empty estimates, but it has ingredients the form never sends"
            )
        return None
    copied_from = (
        origin
        if origin is not None and recipe.is_batch and added_before_fix(origin)
        and same_colour(origin.est_color, recipe.est_color)
        else None
    )
    when = _written_when(recipe, copied_from)
    if not (added_before_fix(recipe) or copied_from is not None):
        return verdict(UNCLEAR, f"{shape}, but {when}, after #557 reached main")
    if grain_bill_reading(stored, grain) == "srm":
        return verdict(UNCLEAR, f"{shape}, but its grain bill says the number is SRM")
    return verdict(CONVERT, f"{shape}; {when}, before #557 reached main")


def typed_candidates(db, *, for_update: bool = False) -> list:
    query = (
        db.query(models.Recipes)
        .filter(
            models.Recipes.est_color.isnot(None),
            models.Recipes.est_color > 0,
            models.Recipes.est_color_source.is_(None),
        )
        .order_by(models.Recipes.id)
    )
    if for_update:
        query = query.with_for_update()
    return query.all()


def judge_typed_colours(db, recipes: Sequence[Any]) -> List[Verdict]:
    origins = _recipes_by_id(db, (r.origin_recipe_id for r in recipes))
    verdicts = []
    for recipe in recipes:
        fermentables = list(recipe.fermentables)
        if any(row.version is not None for row in fermentables):
            continue  # the BeerXML importer's: EST_COLOR is SRM
        has_ingredients = bool(
            fermentables or recipe.hops or recipe.yeasts or recipe.miscs
        )
        verdict = judge_typed_colour(
            recipe, fermentables, has_ingredients,
            origins.get(recipe.origin_recipe_id),
        )
        if verdict is not None:
            verdicts.append(verdict)
    return verdicts


# --- pins -------------------------------------------------------------------- #


def parse_pins(values: Sequence[str], option: str) -> Dict[int, float]:
    pins: Dict[int, float] = {}
    for value in values:
        for item in value.split(","):
            item = item.strip()
            if not item:
                continue
            try:
                key, number = item.split("=", 1)
                pins[int(key)] = float(number)
            except ValueError:
                raise SystemExit(f"{option}: expected ID=NUMBER, got {item!r}")
    return pins


def apply_fermentable_pins(db, verdicts, pins, notes) -> List[Verdict]:
    """Replace or add the verdicts of pinned recipe fermentables."""
    if not pins:
        return list(verdicts)
    by_id = {v.row.id: v for v in verdicts}
    for row_id, number in sorted(pins.items()):
        row = db.get(models.RecipeFermentable, row_id)
        if row is None:
            notes.append(f"--lovibond {row_id}: no such recipe fermentable; skipped")
            continue
        if row.color_source is not None or not same_colour(row.color, number):
            notes.append(
                f"--lovibond {row_id}={_num(number)}: the row holds "
                f"{_num(row.color)} ({row.color_source or 'no marker'}); skipped"
            )
            continue
        stored = float(row.color)
        by_id[row_id] = Verdict(
            row, CONVERT, "pinned with --lovibond", old=stored,
            new=to_stored_malt_colour(stored, "lovibond"),
            source=COLOUR_SOURCE_BEERXML_REPAIRED,
            recipe=db.get(models.Recipes, row.recipe_id),
        )
    return sorted(by_id.values(), key=lambda v: (v.row.recipe_id or 0, v.row.id))


def apply_colour_pins(db, verdicts, pins, notes) -> List[Verdict]:
    """Replace or add the verdicts of pinned recipe colours."""
    if not pins:
        return list(verdicts)
    by_id = {v.row.id: v for v in verdicts}
    for recipe_id, number in sorted(pins.items()):
        recipe = db.get(models.Recipes, recipe_id)
        if recipe is None:
            notes.append(f"--ebc {recipe_id}: no such recipe; skipped")
            continue
        if recipe.est_color_source is not None or not same_colour(recipe.est_color, number):
            notes.append(
                f"--ebc {recipe_id}={_num(number)}: the recipe holds "
                f"{_num(recipe.est_color)} ({recipe.est_color_source or 'no marker'}); skipped"
            )
            continue
        stored = float(recipe.est_color)
        by_id[recipe_id] = Verdict(
            recipe, CONVERT, "pinned with --ebc", old=stored, new=ebc_to_srm(stored),
            source=COLOUR_SOURCE_ENTERED_REPAIRED, recipe=recipe,
        )
    return sorted(by_id.values(), key=lambda v: v.row.id)


# --- writing ----------------------------------------------------------------- #


def write_fermentable_verdicts(db, model, verdicts: Sequence[Verdict]) -> int:
    """``color`` and ``color_source`` for every CONVERT and MARK. No commit."""
    written = 0
    for verdict in verdicts:
        if verdict.state not in (CONVERT, MARK):
            continue
        db.execute(
            update(model)
            .where(model.id == verdict.row.id)
            .values(color=verdict.new, color_source=verdict.source)
            .execution_options(synchronize_session=False)
        )
        written += 1
    return written


def write_colour_verdicts(db, verdicts: Sequence[Verdict]) -> int:
    """``est_color`` and its marker for every CONVERT. No commit."""
    table = models.Recipes
    written = 0
    for verdict in verdicts:
        if verdict.state != CONVERT:
            continue
        db.execute(
            update(table)
            .where(table.id == verdict.row.id)
            .values(
                est_color=verdict.new,
                est_color_source=verdict.source,
                # A repair is not an edit (see ``repair_library``).
                updated_at=table.updated_at,
            )
            .execution_options(synchronize_session=False)
        )
        written += 1
    return written


# --- printing ---------------------------------------------------------------- #


def _counts(verdicts: Sequence[Verdict]) -> Dict[str, int]:
    counts = {CONVERT: 0, MARK: 0, UNCLEAR: 0}
    for verdict in verdicts:
        counts[verdict.state] += 1
    return counts


def _print_fermentables(title: str, verdicts: Sequence[Verdict], where) -> None:
    print(f"\n{title}")
    for state in (CONVERT, MARK, UNCLEAR):
        for v in (v for v in verdicts if v.state == state):
            row = v.row
            head = f"  {state:<8} #{row.id} {row.name} ({row.type or 'no type'}) {where(v)}"
            if state == CONVERT:
                change = f"color {_num(v.old)} -> {_num(v.new)} ({lovibond_note(v)})"
            elif state == MARK:
                change = f"color {_num(v.old)} stays"
            else:
                change = f"color {_num(v.old)} left alone"
            print(f"{head}: {change}; {v.reason}")
    counts = _counts(verdicts)
    print(
        f"  {counts[CONVERT]} to convert, {counts[MARK]} to mark only (number "
        f"unchanged), {counts[UNCLEAR]} unclear (left alone)"
    )


def lovibond_note(verdict: Verdict) -> str:
    return f"{_num(verdict.old)} degL is {_num(lovibond_to_srm(verdict.old))} SRM"


def _recipe_where(v: Verdict) -> str:
    recipe = v.recipe
    return (
        f"in recipe #{recipe.id} {recipe.name}"
        + (" [batch snapshot]" if recipe.is_batch else "")
    )


def _batch_where(v: Verdict) -> str:
    batch = v.recipe
    return f"in batch #{batch.id} {batch.batch_name}"


def _print_colours(verdicts: Sequence[Verdict]) -> None:
    print("\nRecipe colours typed into the new-recipe form (recipes.est_color)")
    for state in (CONVERT, UNCLEAR):
        for v in (v for v in verdicts if v.state == state):
            recipe = v.row
            head = (
                f"  {state:<8} #{recipe.id} {recipe.name}"
                + (" [batch snapshot]" if recipe.is_batch else "")
            )
            if state == CONVERT:
                change = f"est_color {_num(v.old)} -> {_num(v.new)} (EBC -> SRM)"
            else:
                change = (
                    f"est_color {_num(v.old)} left alone (if EBC: "
                    f"{_num(ebc_to_srm(v.old))} SRM)"
                )
            print(f"{head}: {change}; {v.reason}")
    counts = _counts(verdicts)
    print(f"  {counts[CONVERT]} to convert, {counts[UNCLEAR]} unclear (left alone)")


@dataclass
class Plan:
    library: List[LibraryVerdict]
    fermentables: List[Verdict]
    batch_rows: List[Verdict]
    colours: List[Verdict]
    notes: List[str]


def make_plan(db, *, lovibond_pins=None, ebc_pins=None, for_update=False) -> Plan:
    notes: List[str] = []
    library = [
        judge_library_row(row)
        for row in brewfather_library_rows(db, for_update=for_update)
    ]
    fermentables = apply_fermentable_pins(
        db,
        judge_beerxml_fermentables(db, beerxml_candidates(db, for_update=for_update)),
        lovibond_pins or {},
        notes,
    )
    batch_rows = judge_batch_copies(db, fermentables, for_update=for_update)
    colours = apply_colour_pins(
        db,
        judge_typed_colours(db, typed_candidates(db, for_update=for_update)),
        ebc_pins or {},
        notes,
    )
    return Plan(library, fermentables, batch_rows, colours, notes)


def print_plan(plan: Plan) -> None:
    _print_library(plan.library)
    _print_fermentables(
        "BeerXML recipe fermentables (recipe_fermentables, no colour_source yet)",
        plan.fermentables,
        _recipe_where,
    )
    _print_fermentables(
        "Their batch copies (inventory_fermentables, no colour_source yet)",
        plan.batch_rows,
        _batch_where,
    )
    _print_colours(plan.colours)
    for note in plan.notes:
        print(f"\n{note}")


def write_plan(db, plan: Plan) -> Dict[str, int]:
    return {
        "library": repair_library(db, plan.library),
        "fermentables": write_fermentable_verdicts(
            db, models.RecipeFermentable, plan.fermentables
        ),
        "batch_rows": write_fermentable_verdicts(
            db, models.InventoryFermentable, plan.batch_rows
        ),
        "colours": write_colour_verdicts(db, plan.colours),
    }


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #


def _parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m tools.repair_colour_scale",
        description=(
            "Put malt and recipe colours stored on the wrong scale before #557 "
            "back on SRM, and list the ones that cannot be decided by rule "
            "(#558). A dry run unless --apply is given."
        ),
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="print every change (before -> after) and write nothing (the default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="make the changes, in one transaction",
    )
    parser.add_argument(
        "--lovibond",
        action="append",
        default=[],
        metavar="ROW=NUMBER",
        help="recipe fermentable ROW holds NUMBER in Lovibond: convert it (repeatable, or comma-separated)",
    )
    parser.add_argument(
        "--ebc",
        action="append",
        default=[],
        metavar="RECIPE=NUMBER",
        help="recipe RECIPE's est_color NUMBER is EBC: convert it (repeatable, or comma-separated)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    lovibond_pins = parse_pins(args.lovibond, "--lovibond")
    ebc_pins = parse_pins(args.ebc, "--ebc")
    if not args.apply:
        print("Dry run: nothing will be written. Give --apply to write.\n")

    db = get_session_local()()
    try:
        plan = make_plan(
            db, lovibond_pins=lovibond_pins, ebc_pins=ebc_pins, for_update=args.apply
        )
        print_plan(plan)

        if not args.apply:
            db.rollback()
            print("\nDry run: nothing written.")
            return 0

        written = write_plan(db, plan)
        if any(written.values()):
            db.commit()
            print(
                f"\nCommitted: {written['library']} library fermentable(s) repaired, "
                f"{written['fermentables']} recipe fermentable(s) and "
                f"{written['batch_rows']} batch fermentable(s) converted or marked, "
                f"{written['colours']} recipe colour(s) converted."
            )
        else:
            db.rollback()
            print("\nNothing to repair; nothing written.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
