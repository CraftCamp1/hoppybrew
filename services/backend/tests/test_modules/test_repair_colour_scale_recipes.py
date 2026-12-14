"""`python -m tools.repair_colour_scale`: recipe malts, batch rows, typed colours (#558).

The fixture is shaped like what an install can hold from before
``0092_colour_source`` (every marker NULL), one row per rule in the tool's
docstring. The counts it gives are the ones the PR quotes:

=====================================  =======  ====  =======
section                                convert  mark  unclear
=====================================  =======  ====  =======
BeerXML recipe fermentables            3        4     3
their batch copies                     1        1     2
typed recipe colours                   3        -     3
=====================================  =======  ====  =======
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import inspect as sa_inspect

import Database.Models as models
from modules.colour import ebc_to_srm, grist_colour_srm, lovibond_to_srm
from tools import repair_colour_scale as cli

BEFORE_0081 = None  # recipes from before 0081 have no created_at
BEFORE_FIX = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
AFTER_FIX = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
LAST_EDITED = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


def _recipe(db, name, created_at, **fields):
    recipe = models.Recipes(
        name=name, batch_size=20.0, version=1, created_at=created_at,
        updated_at=LAST_EDITED, **fields,
    )
    db.add(recipe)
    db.flush()
    if created_at is None:
        # The server default would date it; a pre-0081 row has no date.
        db.query(models.Recipes).filter_by(id=recipe.id).update(
            {"created_at": None}, synchronize_session=False
        )
    return recipe


def _malt(db, recipe, name, colour, *, type="Grain", version=1, **fields):
    row = models.RecipeFermentable(
        recipe_id=recipe.id, name=name, type=type, version=version, amount=1.0,
        color=colour, **fields,
    )
    db.add(row)
    db.flush()
    return row


def _batch(db, recipe, name):
    batch = models.Batches(
        recipe_id=recipe.id, batch_name=name, batch_number=1, batch_size=20.0,
        brewer="Tester", brew_date=AFTER_FIX,
    )
    db.add(batch)
    db.flush()
    return batch


def _batch_malt(db, batch, name, colour):
    row = models.InventoryFermentable(batch_id=batch.id, name=name, color=colour, amount=1.0)
    db.add(row)
    db.flush()
    return row


ZEROS = dict(est_og=0.0, est_fg=0.0, est_abv=0.0, ibu_method="")


@pytest.fixture
def ids(db_session):
    db = db_session
    made = {}

    # 2. BeerXML imports (version set). A pre-0081 import...
    stout = _recipe(db, "Imported stout", BEFORE_0081, est_color=35.0)
    made["stout"] = stout
    made["crystal"] = _malt(db, stout, "Crystal 60", 60.0)  # by time
    made["lme"] = _malt(db, stout, "Light LME", 8.0, type="Extract")  # SRM already
    made["roast"] = _malt(db, stout, "Roasted barley", 300.0, display_color="300.0 L")
    made["hulls"] = _malt(db, stout, "Rice hulls", 0.0, type="Adjunct")  # no colour
    # ... one imported after #557 reached main ...
    pale = _recipe(db, "Imported pale", AFTER_FIX)
    made["crystal40"] = _malt(
        db, pale, "Crystal 40", round(lovibond_to_srm(40), 2), display_color="40.0 L"
    )  # display says SRM: mark only
    made["pale_malt"] = _malt(db, pale, "Pale malt", 2.0)  # nothing says: unclear
    # ... and two whose display text does not agree with the rest.
    odd = _recipe(db, "Odd import", BEFORE_FIX)
    made["munich"] = _malt(db, odd, "Munich", 13.0, display_color="13.0 SRM")
    made["mystery"] = _malt(db, odd, "Mystery", 25.0, display_color="60 EBC")
    # A batch snapshot of the old stout, made after the fix: copied, so old.
    stout_snapshot = _recipe(
        db, "Imported stout", AFTER_FIX, is_batch=True, origin_recipe_id=stout.id,
    )
    made["snap_crystal"] = _malt(db, stout_snapshot, "Crystal 60", 60.0)
    made["snap_lme"] = _malt(db, stout_snapshot, "Light LME", 8.0, type="Extract")

    # 3. Batch rows.
    stout_batch = _batch(db, stout_snapshot, "Stout batch")
    made["inv_crystal"] = _batch_malt(db, stout_batch, "Crystal 60", 60.0)  # follows
    made["inv_lme"] = _batch_malt(db, stout_batch, "Light LME", 8.0)  # follows (mark)
    made["inv_changed"] = _batch_malt(db, stout_batch, "Crystal 60", 61.0)  # differs
    made["inv_other"] = _batch_malt(db, stout_batch, "Pale malt", 3.0)  # no recipe row
    pale_batch = _batch(db, pale, "Pale batch")
    made["inv_unclear"] = _batch_malt(db, pale_batch, "Pale malt", 2.0)  # recipe unclear

    # Brewfather: neither a BeerXML malt nor the form's shape. Never looked at.
    bf = _recipe(
        db, "From Brewfather", BEFORE_0081, est_color=6.0, est_og=1.05,
        est_fg=1.01, est_abv=5.2, ibu_method="Tinseth",
    )
    made["bf_malt"] = _malt(db, bf, "Pale malt", 3.0, version=None)

    # 4. Typed recipe colours.
    made["typed_2025"] = _recipe(db, "Typed 2025", BEFORE_0081, est_color=18.0, **ZEROS)
    made["typed_2026"] = _recipe(db, "Typed 2026", BEFORE_FIX, est_color=30.0)
    made["typed_snap"] = _recipe(
        db, "Typed 2025", AFTER_FIX, est_color=18.0, is_batch=True,
        origin_recipe_id=made["typed_2025"].id, **ZEROS,
    )
    made["typed_after"] = _recipe(db, "Typed after", AFTER_FIX, est_color=20.0)
    made["api_recipe"] = _recipe(db, "Sent by a script", BEFORE_FIX, est_color=7.0)
    _malt(db, made["api_recipe"], "Pale malt", 3.0, version=None)
    srm_like = _recipe(db, "Zeros but SRM", BEFORE_0081, est_color=1.0, **ZEROS)
    db.add(models.RecipeFermentable(
        recipe_id=srm_like.id, name="Pale malt", type="Grain", amount=4.0, color=3.0
    ))
    db.flush()
    srm_like.est_color = round(grist_colour_srm([(4.0, 3.0)], 20.0), 2)
    made["srm_like"] = srm_like
    made["no_colour"] = _recipe(db, "Typed nothing", BEFORE_0081, est_color=0.0, **ZEROS)

    db.commit()
    return {key: row.id for key, row in made.items()}


def _snapshot(db):
    db.expire_all()
    snap = {}
    for model in (
        models.Recipes, models.RecipeFermentable, models.InventoryFermentable,
        models.LibraryFermentable,
    ):
        keys = [attr.key for attr in sa_inspect(model).column_attrs]
        for row in db.query(model).all():
            snap[(model.__tablename__, row.id)] = {k: getattr(row, k) for k in keys}
    return snap


def _get(db, model, row_id):
    db.expire_all()
    return db.get(model, row_id)


def _section(output, title, until=None):
    part = output.split(title, 1)[1]
    return part.split(until, 1)[0] if until else part


FERMENTABLES = "BeerXML recipe fermentables"
BATCH_ROWS = "Their batch copies"
TYPED = "Recipe colours typed into the new-recipe form"


def test_the_dry_run_writes_nothing_and_says_what_it_would_do(ids, db_session, capsys):
    before = _snapshot(db_session)

    assert cli.main([]) == 0
    output = capsys.readouterr().out

    assert _snapshot(db_session) == before
    malts = _section(output, FERMENTABLES, BATCH_ROWS)
    assert "3 to convert, 4 to mark only (number unchanged), 3 unclear" in malts
    assert f"convert  #{ids['crystal']} Crystal 60 (Grain) in recipe" in malts
    assert "color 60 -> 80.516 (60 degL is 80.516 SRM)" in malts
    assert "before #557 reached main" in malts
    assert "display_color '300.0 L' is that number in Lovibond" in malts
    assert f"mark     #{ids['lme']} Light LME (Extract)" in malts
    assert "a liquid extract's COLOR is SRM already" in malts
    assert "display_color '40.0 L' is that number in SRM" in malts
    assert f"unclear  #{ids['pale_malt']} Pale malt" in malts
    assert "after #557 reached main, and nothing in the row says which scale" in malts
    assert "display_color '13.0 SRM' says SRM, but its recipe was added 2026-11-20" in malts
    assert "its recipe was added before 8 Dec 2026 (no created_at)" in malts
    assert "display_color '60 EBC' is neither Lovibond nor SRM" in malts
    assert f"copied from recipe #{ids['stout']}, added before 8 Dec 2026" in malts
    assert "[batch snapshot]" in malts

    batch_rows = _section(output, BATCH_ROWS, TYPED)
    assert "1 to convert, 1 to mark only (number unchanged), 2 unclear" in batch_rows
    assert f"follows recipe row #{ids['snap_crystal']}" in batch_rows
    assert "its colour is not its recipe row's" in batch_rows
    assert f"its recipe row #{ids['pale_malt']} is unclear" in batch_rows
    assert f"#{ids['inv_other']} " not in batch_rows

    typed = _section(output, TYPED)
    assert "3 to convert, 3 unclear (left alone)" in typed
    assert "est_color 18 -> 9.137 (EBC -> SRM)" in typed
    assert "est_color 30 -> 15.228 (EBC -> SRM)" in typed
    assert "like the form until 21 Oct 2026" in typed
    assert "like the form since 21 Oct 2026" in typed
    assert "after #557 reached main" in typed
    assert "it has ingredients the form never sends" in typed
    assert "its grain bill says the number is SRM" in typed
    for absent in ("From Brewfather", "Imported stout", "Typed nothing"):
        assert absent not in typed


def test_apply_converts_and_marks_exactly_the_rows_it_listed(ids, db_session, capsys):
    before = _snapshot(db_session)

    assert cli.main(["--apply"]) == 0
    assert (
        "Committed: 0 library fermentable(s) repaired, 7 recipe fermentable(s) and "
        "2 batch fermentable(s) converted or marked, 3 recipe colour(s) converted."
    ) in capsys.readouterr().out

    after = _snapshot(db_session)
    expected = {
        ("recipe_fermentables", ids["crystal"]): (lovibond_to_srm(60), "beerxml-repaired"),
        ("recipe_fermentables", ids["roast"]): (lovibond_to_srm(300), "beerxml-repaired"),
        ("recipe_fermentables", ids["snap_crystal"]): (lovibond_to_srm(60), "beerxml-repaired"),
        ("recipe_fermentables", ids["lme"]): (8.0, "beerxml"),
        ("recipe_fermentables", ids["hulls"]): (0.0, "beerxml"),
        ("recipe_fermentables", ids["crystal40"]): (round(lovibond_to_srm(40), 2), "beerxml"),
        ("recipe_fermentables", ids["snap_lme"]): (8.0, "beerxml"),
        ("inventory_fermentables", ids["inv_crystal"]): (lovibond_to_srm(60), "beerxml-repaired"),
        ("inventory_fermentables", ids["inv_lme"]): (8.0, "beerxml"),
    }
    typed = {
        ids["typed_2025"]: ebc_to_srm(18.0),
        ids["typed_2026"]: ebc_to_srm(30.0),
        ids["typed_snap"]: ebc_to_srm(18.0),
    }
    changed = {key for key, values in after.items() if values != before[key]}
    assert changed == set(expected) | {("recipes", i) for i in typed}

    for key, (value, source) in expected.items():
        assert after[key]["color"] == pytest.approx(value), key
        assert after[key]["color_source"] == source, key
        # Nothing but the colour and its marker.
        rest = {k: v for k, v in after[key].items() if k not in ("color", "color_source")}
        assert rest == {
            k: v for k, v in before[key].items() if k not in ("color", "color_source")
        }
    for recipe_id, value in typed.items():
        row = after[("recipes", recipe_id)]
        assert row["est_color"] == pytest.approx(value)
        assert row["est_color_source"] == "entered-repaired"
        # A repair is not an edit.
        assert row["updated_at"] == before[("recipes", recipe_id)]["updated_at"]


def test_a_second_apply_changes_nothing(ids, db_session, capsys):
    cli.main(["--apply"])
    once = _snapshot(db_session)
    capsys.readouterr()

    assert cli.main(["--apply"]) == 0
    output = capsys.readouterr().out

    assert _snapshot(db_session) == once
    assert "0 to convert, 0 to mark only (number unchanged), 3 unclear" in output
    assert "0 to convert, 0 to mark only (number unchanged), 2 unclear" in output
    assert "0 to convert, 3 unclear (left alone)" in output
    assert "Nothing to repair; nothing written." in output


def test_a_pinned_row_is_converted_with_its_batch_copy(ids, db_session, capsys):
    pin = f"--lovibond={ids['pale_malt']}=2"
    assert cli.main(["--apply", pin, f"--ebc={ids['typed_after']}=20"]) == 0
    capsys.readouterr()

    malt = _get(db_session, models.RecipeFermentable, ids["pale_malt"])
    assert (malt.color, malt.color_source) == (
        pytest.approx(lovibond_to_srm(2)), "beerxml-repaired"
    )
    copy = _get(db_session, models.InventoryFermentable, ids["inv_unclear"])
    assert (copy.color, copy.color_source) == (
        pytest.approx(lovibond_to_srm(2)), "beerxml-repaired"
    )
    typed = _get(db_session, models.Recipes, ids["typed_after"])
    assert (typed.est_color, typed.est_color_source) == (
        pytest.approx(ebc_to_srm(20)), "entered-repaired"
    )

    # The same pins again find the rows changed and skip them.
    before = _snapshot(db_session)
    assert cli.main(["--apply", pin, f"--ebc={ids['typed_after']}=20"]) == 0
    output = capsys.readouterr().out
    assert _snapshot(db_session) == before
    assert f"--lovibond {ids['pale_malt']}=2: the row holds 1.949 (beerxml-repaired); skipped" in output
    assert f"--ebc {ids['typed_after']}=20: the recipe holds 10.152 (entered-repaired); skipped" in output


def test_a_pin_on_the_wrong_number_is_skipped(ids, db_session, capsys):
    before = _snapshot(db_session)
    assert cli.main([f"--lovibond={ids['pale_malt']}=3", "--ebc=999999=1"]) == 0
    output = capsys.readouterr().out
    assert _snapshot(db_session) == before
    assert f"--lovibond {ids['pale_malt']}=3: the row holds 2 (no marker); skipped" in output
    assert "--ebc 999999: no such recipe; skipped" in output


def test_a_bad_pin_is_refused():
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--lovibond", "twelve"])
    assert "expected ID=NUMBER" in str(exit_info.value)


def test_rows_written_since_0092_are_never_looked_at(db_session, capsys):
    recipe = _recipe(
        db_session, "New import", BEFORE_0081, est_color=18.0,
        est_color_source="entered", **ZEROS,
    )
    _malt(db_session, recipe, "Crystal 60", 60.0, color_source="beerxml")
    db_session.commit()
    before = _snapshot(db_session)

    assert cli.main(["--apply"]) == 0
    output = capsys.readouterr().out
    assert _snapshot(db_session) == before
    assert "New import" not in output


@pytest.mark.parametrize(
    "text, parsed",
    [
        ("60.0 L", (60.0, "lovibond")),
        ("60 °L", (60.0, "lovibond")),
        ("3,5 Lovibond", (3.5, "lovibond")),
        ("80.5 SRM", (80.5, "srm")),
        ("158 ebc", (158.0, "ebc")),
        ("dark", None),
        ("", None),
        (None, None),
    ],
)
def test_display_colour_is_read(text, parsed):
    assert cli.parse_display_colour(text) == parsed


@pytest.mark.parametrize(
    "display, stored, reading",
    [
        ("60.0 L", 60, "lovibond"),
        ("60.0 L", 80.516, "srm"),
        ("60.0 L", 81, "srm"),  # the INTEGER column rounded it
        ("80.5 SRM", 60, "lovibond"),
        ("158 EBC", 80, "srm"),
        ("60.0 L", 30, "neither"),
        ("1.8 L", 2, None),  # too pale to tell the scales apart
        (None, 60, None),
    ],
)
def test_display_reading(display, stored, reading):
    assert cli.display_reading(display, stored) == reading


@pytest.mark.parametrize(
    "est_color, grain, reading",
    [
        (18.0, 9.0, "ebc"),
        (9.0, 9.0, "srm"),
        (10.5, 9.0, "srm"),  # Brewfather sits ~14 % above Morey
        (13.0, 9.0, None),  # between the two windows
        (18.0, None, None),
    ],
)
def test_grain_bill_reading(est_color, grain, reading):
    assert cli.grain_bill_reading(est_color, grain) == reading
