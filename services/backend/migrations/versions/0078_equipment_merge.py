"""One equipment row per pot: merge the duplicates and point recipes at them (#451).

Part two of three. ``0077`` added the columns; this one moves the data.

What it is fixing, measured on a read-only dump of the original install's
database taken 2026-10-25 and restored into a throwaway PostgreSQL:
``equipment`` holds **40 rows and not one shared profile** -- every row has a
``recipe_id``, so all 40 are per-recipe snapshots the Brewfather import made,
and the library the Equipment Profiles page lists is empty. Behind them are
**five actual pots**:

===========================  ====
base name                    rows
===========================  ====
40 L pot                       23
70 L pot                       13
30 L all-in-one                 2
40 L all-in-one                 1
30 L all-in-one (another)       1
===========================  ====

The ``(2)``..``(23)`` suffixes are ``_unique_name``'s, appended every time the
importer's own value-match failed -- and it failed every time, because the
match included ``batch_size``, ``boil_size``, ``boil_time`` and the two
efficiencies, which differ on every recipe.

The owner of the original install approved the merge on 2026-10-25, along
with the renames below.

The merge rule, and why it is mechanical
----------------------------------------
Group by the name with its ``(n)`` suffix and case stripped; keep the lowest
id; repoint every recipe and batch at it; delete the rest.

Before deleting anything it **asserts that the columns describing the hardware
are identical inside each group** and raises if they are not. Measured: they
are, for all five groups and all eight columns. If a future install's data
disagrees, this refuses to run rather than silently picking one row's numbers
-- a migration that guesses about brewing gear is worse than one that stops.

What is deliberately *not* part of that assertion:

- ``batch_size``, ``boil_size``, ``boil_time`` -- the whole point. They belong
  to the recipe, which already stores all three (``batch_size`` matches the
  owning recipe in 40/40 rows, ``boil_time`` in 40/40, and ``boil_size`` is the
  recipe's value truncated to a whole number). ``0079`` drops them.
- ``brewhouse_efficiency`` and ``mash_efficiency`` -- a brew-day measurement,
  not a property of the steel. They varied inside every group. The survivor
  gets the **mean of its group, rounded to one decimal**, which is the one
  number that is neither invented nor an arbitrary row's: it is what that
  brewhouse has actually averaged. (The design note said NULL; the mean
  is better, because NULL would leave every new batch with no efficiency
  default at all.)
- ``top_up_kettle`` -- cleared. It was mapped from Brewfather's
  ``postBoilKettleVol``, the volume *in* the kettle after the boil, so it
  equals the batch size on 23 of the 40 rows. It is a batch size wearing a
  hardware column's name, which is this issue in miniature. (#453)
- ``tun_volume`` -- **moved to ``lauter_deadspace``**, which is where it
  belongs. The old importer read it from ``mashTunDeadSpace``
  (``"tun_volume": _as_int(bf_equip.get("mashTunDeadSpace"))``), so every
  value in that column is a dead space wearing the wrong label, and
  ``lauter_deadspace`` was never written at all. This is a relabel, not a
  guess: the source field is named in the code that wrote it. The original
  install had a few litres or NULL per pot. (#453)
- ``hop_utilization`` -- ``1`` on all 40 rows, because Brewfather sends a
  factor (1.0) and the column is a percentage. Set to 100. A profile claiming
  1 % utilisation would make any IBU calculation that read it absurd. (#453)

``evap_rate`` is left as it is, at 0 on all 40 rows. That is implausible for a
boil, but unlike the two above it is not a unit error or a wrong quantity --
it is what the source said, and the planning card already falls back to
10 %/hr when it is falsy.

The owner settled what should happen to it instead (2026-10-26): not a
figure typed into a profile, which is a guess dressed as a setting, but one
derived from measurements taken during the brew -- *"we dont really know what
the losses are until we have brewed"*. That is #457, and this migration
writing a plausible-looking number here would have got in its way.

Capacity and names
------------------
``max_volume`` is read from the name where the name states one -- "Kettle
70L" is a 70 L pot -- which is a rule that works on any install, not
just this one. ``_CANONICAL`` then supplies the tidy name and, for the one pot
whose name carries no number, the capacity:

- One all-in-one system's name carried no number. Its capacity, **30 L**
  maximum pre-boil volume, was looked up in the manufacturer's specification
  (the original install's rows for it are 23 L and 25 L batches, inside the
  stated 10-25 L range), and the model number was added to its name so it
  reads as a model beside its larger sibling instead of as a missing suffix.
- The two pots of one brand get one capitalisation and one spacing, both with
  their unit.

Keyed by name, so on any other install every one of these is a no-op; the
generic merge above still applies. This follows ``0070``, which is equally
specific to the rows it found, rather than ``0072``, which refused to bake in
install data -- that refusal was about **usernames** and open-sourcing (#360),
and the model name of a kettle is neither personal nor portable in the same
way.

Reversibility, stated plainly
-----------------------------
**The downgrade cannot restore the 35 deleted rows.** It restores the schema's
shape -- ``equipment.recipe_id`` refilled from ``recipes.equipment_id``, and
that column cleared -- and nothing more. The rollback for the release
containing this migration is therefore **the pre-deploy dump plus the previous
image**, not an image rollback and not a downgrade. Nothing is actually lost
by the merge (the deleted rows held no number the recipe does not already
hold), but "nothing is lost" is a claim about meaning, not about row counts.

Revision ID: 0078_equipment_merge
Revises: 0077_equipment_pot_cols
Create Date: 2026-10-25
"""

import re

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0078_equipment_merge"
down_revision = "0077_equipment_pot_cols"
branch_labels = None
depends_on = None


# The columns that describe the pot. Identical inside every group on live;
# asserted before anything is deleted.
HARDWARE_COLUMNS = (
    "tun_volume",
    "tun_weight",
    "tun_specific_heat",
    "top_up_water",
    "trub_chiller_loss",
    "evap_rate",
    "calc_boil_volume",
    "lauter_deadspace",
)

# base name (lower-cased, suffix stripped) -> (tidy name, capacity in litres)
# A capacity of None means "read it from the name", which the four named pots
# all state.
_CANONICAL = {
    "brewster beacon 70l": ("Brewster Beacon 70 L", 70.0),
    "brewster beacon 40": ("Brewster Beacon 40 L", 40.0),
    "grainfather": ("Grainfather G30", 30.0),
    "grainfather g40": ("Grainfather G40", 40.0),
    "veerpolder easybrew 30l": ("Veerpolder Easybrew 30 L", 30.0),
}

_SUFFIX = re.compile(r"\s*\(\d+\)$")
# A trailing capacity stated in the name: "... 70L", "... 30 l", "... 40".
_CAPACITY_IN_NAME = re.compile(r"(\d+(?:[.,]\d+)?)\s*[lL]?$")


def base_name(name) -> str:
    """The name with its ``(n)`` suffix and case removed."""
    return _SUFFIX.sub("", (name or "").strip()).strip().lower()


def capacity_from_name(name):
    """The litres a name states, or None when it states none.

    "Kettle 70L" -> 70.0. "Kettle" -> None. Generic on purpose: it is the part
    of this migration that is useful to an install other than the original
    one.
    """
    match = _CAPACITY_IN_NAME.search((name or "").strip())
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:  # pragma: no cover - the regex already guarantees this
        return None


def _mean(values):
    """Mean of the non-null values, to one decimal, or None if there are none."""
    present = [float(v) for v in values if v is not None]
    if not present:
        return None
    return round(sum(present) / len(present), 1)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("equipment"):
        return
    columns = {column["name"] for column in insp.get_columns("equipment")}
    if "recipe_id" not in columns:
        # Already merged, or an install that never had the inverted link.
        return
    hardware = [c for c in HARDWARE_COLUMNS if c in columns]

    rows = bind.execute(
        sa.text(
            "SELECT id, name, recipe_id, brewhouse_efficiency, mash_efficiency%s "  # nosec B608 # columns come from the HARDWARE_COLUMNS constant
            "FROM equipment ORDER BY id"
            % "".join(", " + c for c in hardware)
        )
    ).mappings().all()
    if not rows:
        return

    groups = {}
    for row in rows:
        groups.setdefault(base_name(row["name"]), []).append(row)

    for key, members in groups.items():
        # Refuse rather than guess. A group whose hardware disagrees is not a
        # duplicate of one pot, and picking a row's numbers would silently
        # change what the brewer's gear is.
        reference = members[0]
        for column in hardware:
            seen = {member[column] for member in members}
            if len(seen) > 1:
                raise RuntimeError(
                    "Refusing to merge equipment profiles named %r: %s differs "
                    "across ids %s (%s). These are not copies of one pot; "
                    "reconcile them by hand, then re-run."
                    % (
                        reference["name"],
                        column,
                        [m["id"] for m in members],
                        sorted(str(v) for v in seen),
                    )
                )

        survivor = members[0]["id"]
        doomed = [m["id"] for m in members[1:]]
        owning_recipes = [m["recipe_id"] for m in members if m["recipe_id"]]

        # 1. Every recipe that owned a copy now points at the survivor.
        if owning_recipes:
            bind.execute(
                sa.text(
                    "UPDATE recipes SET equipment_id = :survivor WHERE id IN :ids"
                ).bindparams(sa.bindparam("ids", expanding=True)),
                {"survivor": survivor, "ids": owning_recipes},
            )

        # 2. Every batch planned on a copy now points at the survivor. Done
        #    before the delete, so `ON DELETE SET NULL` never gets the chance
        #    to blank a brewing batch's equipment -- the exact damage #411
        #    note 7 measured.
        if doomed:
            bind.execute(
                sa.text(
                    "UPDATE batches SET equipment_id = :survivor "
                    "WHERE equipment_id IN :ids"
                ).bindparams(sa.bindparam("ids", expanding=True)),
                {"survivor": survivor, "ids": doomed},
            )
            bind.execute(
                sa.text("DELETE FROM equipment WHERE id IN :ids").bindparams(
                    sa.bindparam("ids", expanding=True)
                ),
                {"ids": doomed},
            )

        # 3. The survivor becomes a library row: no owner, a tidy name, a
        #    capacity, the group's average efficiency, and the two mismapped
        #    columns put right.
        tidy_name, capacity = _CANONICAL.get(key, (None, None))
        if capacity is None:
            capacity = capacity_from_name(reference["name"])
        # The dead space is moved out of `tun_volume`, where the old importer
        # put it, and only when `lauter_deadspace` is still empty -- a value
        # somebody has since typed in is newer than this migration and wins.
        deadspace = reference["lauter_deadspace"]
        if deadspace is None:
            deadspace = reference["tun_volume"]
            tun_volume = None
        else:
            tun_volume = reference["tun_volume"]

        updates = {
            "recipe_id": None,
            "max_volume": capacity,
            "tun_volume": tun_volume,
            "lauter_deadspace": deadspace,
            "top_up_kettle": None,
            "brewhouse_efficiency": _mean(
                [m["brewhouse_efficiency"] for m in members]
            ),
            "mash_efficiency": _mean([m["mash_efficiency"] for m in members]),
        }
        if tidy_name:
            updates["name"] = tidy_name
        assignments = ", ".join("%s = :%s" % (c, c) for c in updates)
        bind.execute(
            sa.text(
                "UPDATE equipment SET %s, hop_utilization = CASE "  # nosec B608 # column names are fixed keys; values are bound parameters
                "WHEN hop_utilization IS NULL THEN NULL "
                "WHEN hop_utilization <= 1.5 THEN hop_utilization * 100 "
                "ELSE hop_utilization END WHERE id = :pk" % assignments
            ),
            {**updates, "pk": survivor},
        )


def downgrade() -> None:
    """Restore the shape, not the rows. See the module docstring.

    ``equipment.recipe_id`` is refilled from ``recipes.equipment_id`` -- the
    lowest recipe id per profile, because ``recipe_id`` is a scalar and the
    merge collapsed many recipes onto one row -- and ``recipes.equipment_id``
    is cleared. The deleted rows, the original names and the per-recipe
    efficiencies do **not** come back; the pre-deploy dump is what does that.
    """
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("equipment") or not insp.has_table("recipes"):
        return
    columns = {column["name"] for column in insp.get_columns("equipment")}
    if "recipe_id" not in columns:
        return

    bind.execute(
        sa.text(
            "UPDATE equipment SET recipe_id = ("
            "  SELECT MIN(r.id) FROM recipes r WHERE r.equipment_id = equipment.id"
            ") WHERE recipe_id IS NULL"
        )
    )
    bind.execute(sa.text("UPDATE recipes SET equipment_id = NULL"))
