"""`python -m tools.repair_colour_scale`, the colour data repair (#558).

The lead runs it without arguments (a dry run) on a copy of live first and
``--apply`` after review, so the things that must hold are: the dry run writes
nothing, the repair touches exactly the rows the database shows are on the old
scale, everything else is left as it was (and listed when it is a candidate),
and a second ``--apply`` changes nothing.

This half is the Brewfather library; ``test_repair_colour_scale_recipes.py``
is the recipe fermentables, their batch copies and the typed recipe colours.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import inspect as sa_inspect

import Database.Models as models
from modules.brewfather_importer import import_library_fermentable
from modules.colour import ebc_to_srm
from tools import repair_colour_scale as cli

#: Long before any test runs, so a repair that stamped ``updated_at`` would show.
LAST_EDITED = datetime(2026, 1, 2, 3, 4, tzinfo=timezone.utc)


def _before_557(name, colour, lovibond, bf_id, **extra):
    """A library row as the Brewfather importer wrote it before #557."""
    return models.LibraryFermentable(
        name=name,
        aliases=[{"brewfather_id": bf_id}],
        color_ebc_min=colour,
        color_ebc_max=colour,
        color_srm_min=round(ebc_to_srm(colour), 2),
        color_srm_max=round(ebc_to_srm(colour), 2),
        color_lovibond=lovibond,
        updated_at=LAST_EDITED,
        **extra,
    )


@pytest.fixture
def rows(db_session):
    """Every kind of row the repair has to tell apart, committed."""
    made = {
        # Brewfather's own record for a 200 EBC caramel malt and a pale malt.
        "caramel": _before_557("Caramel 200", 101.52, 75.5, "bf-caramel"),
        "pilsner": _before_557("Pilsner", 1.6, 1.7, "bf-pils"),
        # A whole-number colour, as Brewfather sends many.
        "munich": _before_557("Munich", 8, 6.5, "bf-munich"),
        # Brewfather, but nothing to read the scale by: left alone.
        "no_lovibond": _before_557("Mystery malt", 20, None, "bf-mystery"),
        # Brewfather, but edited since: left alone.
        "edited": models.LibraryFermentable(
            name="Edited malt",
            aliases=[{"brewfather_id": "bf-edited"}],
            color_ebc_min=10.0,
            color_ebc_max=12.0,
            color_srm_min=5.08,
            color_srm_max=6.09,
            color_lovibond=7.9,
        ),
        # Brewfather, too pale for the two readings to differ.
        "sugar": _before_557("Table sugar", 0.3, 0.8, "bf-sugar"),
        "rice_hulls": _before_557("Rice hulls", 0, 0, "bf-hulls"),
        # Not from Brewfather at all (a supplier catalogue row, EBC as sold).
        "viking": models.LibraryFermentable(
            name="Viking Caramel 150",
            aliases=["Cara 150", "Crystal 150"],
            color_ebc_min=150.0,
            color_ebc_max=150.0,
            color_srm_min=76.14,
            color_srm_max=76.14,
            color_lovibond=None,
        ),
    }
    for row in made.values():
        db_session.add(row)
    # One imported since #557: already right, and must stay exactly so.
    made["since_557"] = import_library_fermentable(
        db_session,
        {"_id": "bf-since", "name": "Pale Ale", "color": 3.045685, "lovibond": 2.8},
        {},
    )
    db_session.commit()
    return {key: row.id for key, row in made.items()}


def _snapshot(db):
    """Every column of every library fermentable, recipe and recipe fermentable."""
    db.expire_all()
    snap = {}
    for model in (models.LibraryFermentable, models.Recipes, models.RecipeFermentable):
        keys = [attr.key for attr in sa_inspect(model).column_attrs]
        for row in db.query(model).all():
            snap[(model.__tablename__, row.id)] = {k: getattr(row, k) for k in keys}
    return snap


def _row(db, row_id):
    db.expire_all()
    return db.get(models.LibraryFermentable, row_id)


def test_without_arguments_it_is_a_dry_run(rows, db_session, capsys):
    before = _snapshot(db_session)
    assert cli.main([]) == 0
    output = capsys.readouterr().out
    assert _snapshot(db_session) == before
    assert output.startswith("Dry run: nothing will be written.")
    assert "Dry run: nothing written." in output


def test_dry_run_and_apply_cannot_be_given_together():
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--dry-run", "--apply"])
    assert exit_info.value.code == 2


def test_dry_run_writes_nothing_and_shows_before_and_after(rows, db_session, capsys):
    before = _snapshot(db_session)

    assert cli.main(["--dry-run"]) == 0
    output = capsys.readouterr().out

    assert _snapshot(db_session) == before
    assert "Dry run: nothing written." in output
    assert f"#{rows['caramel']} Caramel 200" in output
    assert "color_ebc_min/max  101.52 -> 199.99" in output
    assert "color_srm_min/max  51.53 -> 101.52" in output
    assert "3 to repair, 1 already right, 1 without a colour, 3 unclear" in output
    assert "of 8 from Brewfather" in output
    assert "no Lovibond to tell the scale by" in output
    assert "min and max differ" in output
    assert "too pale to tell" in output
    assert "Viking" not in output


def test_apply_repairs_the_rows_on_the_wrong_scale(rows, db_session, capsys):
    assert cli.main(["--apply"]) == 0
    assert "Committed: 3 library fermentable(s) repaired," in capsys.readouterr().out

    caramel = _row(db_session, rows["caramel"])
    assert caramel.color_srm_min == caramel.color_srm_max == 101.52
    assert caramel.color_ebc_min == caramel.color_ebc_max == 199.99
    assert caramel.color_lovibond == 75.5
    pilsner = _row(db_session, rows["pilsner"])
    assert (pilsner.color_srm_min, pilsner.color_ebc_min) == (1.6, 3.15)
    munich = _row(db_session, rows["munich"])
    assert (munich.color_srm_min, munich.color_ebc_min) == (8.0, 15.76)
    # A repair is not an edit: the rows keep their last-edited time.
    for key in ("caramel", "pilsner", "munich"):
        assert _row(db_session, rows[key]).updated_at == LAST_EDITED


def test_a_repaired_row_is_what_the_importer_writes_since_557(rows, db_session):
    cli.main(["--apply"])
    repaired = _row(db_session, rows["caramel"])
    fresh = import_library_fermentable(
        db_session, {"_id": "x", "name": "Caramel 200", "color": 101.52, "lovibond": 75.5}, {}
    )
    for column in ("color_ebc_min", "color_ebc_max", "color_srm_min", "color_srm_max"):
        assert getattr(repaired, column) == getattr(fresh, column)
    db_session.rollback()


def test_apply_leaves_every_other_row_alone(rows, db_session):
    untouched = ("no_lovibond", "edited", "sugar", "rice_hulls", "viking", "since_557")
    before = _snapshot(db_session)

    cli.main(["--apply"])

    after = _snapshot(db_session)
    for key in untouched:
        table_key = ("library_fermentables", rows[key])
        assert after[table_key] == before[table_key], key
    changed = {
        key for key, values in after.items() if values != before[key]
    }
    assert changed == {
        ("library_fermentables", rows[key]) for key in ("caramel", "pilsner", "munich")
    }


def test_a_second_apply_changes_nothing(rows, db_session, capsys):
    cli.main(["--apply"])
    once = _snapshot(db_session)
    capsys.readouterr()

    assert cli.main(["--apply"]) == 0
    output = capsys.readouterr().out

    assert _snapshot(db_session) == once
    assert "0 to repair, 4 already right" in output
    assert "Nothing to repair; nothing written." in output


@pytest.mark.parametrize(
    "ebc, srm, lovibond, state",
    [
        (101.52, 51.53, 75.5, cli.WRONG),  # before #557
        (199.99, 101.52, 75.5, cli.RIGHT),  # since #557, or repaired
        (1.6, 0.81, 1.7, cli.WRONG),
        (3.15, 1.6, 1.7, cli.RIGHT),
        (0.3, 0.15, 0.8, cli.UNCLEAR),  # too pale to tell
        (40.0, 20.3, 3.0, cli.UNCLEAR),  # Lovibond fits neither column
        (40.0, 25.0, 30.0, cli.UNCLEAR),  # not one colour on two scales
    ],
)
def test_the_scale_is_read_from_the_lovibond(ebc, srm, lovibond, state):
    row = models.LibraryFermentable(
        name="x",
        color_ebc_min=ebc,
        color_ebc_max=ebc,
        color_srm_min=srm,
        color_srm_max=srm,
        color_lovibond=lovibond,
    )
    assert cli.judge_library_row(row).state == state


@pytest.mark.parametrize(
    "aliases, ids",
    [
        ([{"brewfather_id": "abc"}], ["abc"]),
        ('[{"brewfather_id": "abc"}]', ["abc"]),
        (["Cara 150", {"other": 1}], []),
        (None, []),
        ("not json", []),
    ],
)
def test_brewfather_rows_are_the_ones_the_importer_marked(aliases, ids):
    assert cli.brewfather_ids(aliases) == ids
