"""
Shared enums for the application
"""

from enum import Enum


class BatchStatus(str, Enum):
    """Batch workflow status enum

    ``PACKAGING`` is a legacy value (2.3.0). Packaging is no longer a phase:
    it is the step from fermenting into conditioning, recorded by
    ``POST /batches/{id}/package``. The value stays so old rows, imports and
    the ``ck_batches_status`` constraint still read; migration 0096 moved
    every batch that was in it to conditioning, and nothing moves into it.
    """

    PLANNING = "planning"
    BREWING = "brewing"
    FERMENTING = "fermenting"
    CONDITIONING = "conditioning"
    PACKAGING = "packaging"
    COMPLETE = "complete"
    ARCHIVED = "archived"


# Valid state transitions for batch workflow
# Allows both forward progression and backward movement for flexibility
# (e.g., if you need to revisit a previous phase to make corrections).
#
# The phases are planning -> brewing -> fermenting -> conditioning -> complete.
# Kegging or bottling is the move from fermenting into conditioning: the beer
# conditions and carbonates in the keg or the bottle. ``packaging`` has no way
# in; its way out is kept for a batch that is still in it.
BATCH_STATUS_TRANSITIONS = {
    BatchStatus.PLANNING: [
        BatchStatus.BREWING,
        BatchStatus.ARCHIVED
    ],
    BatchStatus.BREWING: [
        BatchStatus.PLANNING,      # Can go back to planning
        BatchStatus.FERMENTING,
        BatchStatus.ARCHIVED
    ],
    BatchStatus.FERMENTING: [
        BatchStatus.PLANNING,      # Can reset to planning
        BatchStatus.BREWING,       # Can go back to brewing
        BatchStatus.CONDITIONING,  # Kegged or bottled
        BatchStatus.ARCHIVED
    ],
    BatchStatus.CONDITIONING: [
        BatchStatus.PLANNING,      # Can reset to planning
        BatchStatus.BREWING,       # Can go back to brewing
        BatchStatus.FERMENTING,    # Can go back to fermentation
        BatchStatus.COMPLETE,
        BatchStatus.ARCHIVED
    ],
    BatchStatus.PACKAGING: [       # Legacy: no way in, only out
        BatchStatus.PLANNING,
        BatchStatus.CONDITIONING,
        BatchStatus.COMPLETE,
        BatchStatus.ARCHIVED
    ],
    BatchStatus.COMPLETE: [
        BatchStatus.CONDITIONING,  # Can go back if needed
        BatchStatus.ARCHIVED
    ],
    BatchStatus.ARCHIVED: [],  # Terminal state - no way back
}


# ---------------------------------------------------------------------------
# Beverage types (docs/beverage-types.md)
# ---------------------------------------------------------------------------
#
# What a recipe or a batch makes. One closed set, defined once and read by the
# ``recipes`` and ``batches`` CHECK constraints, the ``0097_beverage_type``
# migration that creates them, and the ``Literal`` the request schema and the
# list filters validate against -- the same arrangement as the packaging
# tuples below.
#
# Adding a drink starts with a value here; ``modules/beverage_types.py`` holds
# what the server knows about each one (its label and process steps), and a
# new value needs a revision that re-creates the two CHECKs.
#
# Every value fits the columns' ``VARCHAR(16)``.
BEVERAGE_TYPES = ("beer", "cider")

# What every row was before the column existed, and what every create path
# that does not say otherwise makes: the importers, the seeds, a recipe posted
# without the field.
DEFAULT_BEVERAGE_TYPE = "beer"
BEVERAGE_TYPE_LENGTH = 16


# ---------------------------------------------------------------------------
# Packaging (#399; design note sections 3.2 and 4.3)
# ---------------------------------------------------------------------------
#
# Three closed value sets, each defined once and read by four places that would
# otherwise drift apart: the ``batches`` CHECK constraints, the ``0064``
# migration that creates them, the ``Literal`` types the packaging request
# validates against, and the backfill that maps Brewfather's vocabulary onto
# them. ``ck_batches_status`` is generated from ``BatchStatus`` for exactly this
# reason (#227); these follow it.
#
# Plain tuples rather than ``Enum`` subclasses because nothing needs behaviour
# attached to a value -- the only consumers are a SQL ``IN`` list and a
# ``typing.Literal``, and ``Literal[*SomeEnum]`` is not expressible.

# How the beer left the fermenter. ``both`` is one packaging event split across
# a keg and bottles; the design note keeps it as a label with one carbonation
# setting rather than modelling a split (0 live rows carry both today).
PACKAGE_TYPES = ("keg", "bottles", "both")

# How it was carbonated. ``none`` is a real answer: a still beer, or one
# packaged flat to be carbonated later.
CARBONATION_METHODS = ("priming", "forced", "none")

# What it was primed with. A closed set because each value has a CO2 yield
# attached to it in ``modules.brewing_calculations.PRIMING_SUGAR_FACTORS``; a
# value outside this set has no factor, so the achieved CO2 volumes could not
# be derived from the record.
PRIMING_SUGAR_TYPES = ("table", "corn", "dme", "honey")

# Days from packaging to "ready to drink", per carbonation method (design note
# 4.2): forced carbonation is at pressure in about a week, priming needs one to
# three weeks warm. These are *suggestions the client may send* -- the server
# never writes ``ready_to_drink_date`` on its own, because a date nobody chose
# presented as fact is the bug the calendar has today. ``none`` has no
# suggestion: a still beer is ready when it is packaged, and guessing would be
# worse than leaving the field empty.
READY_TO_DRINK_DAYS = {"forced": 7, "priming": 14, "none": None}

# The beer-temperature window every schema bounds a Celsius field with. It
# mirrors ``modules.brewing_calculations._coerce_temperature_c``: wide enough
# for a cold crash at one end and a warm bottle-conditioning cupboard at the
# other, and narrow enough that a Fahrenheit value typed in by mistake is
# refused -- the class of bug #397 and #398 were.
#
# Here rather than in one of the schema modules so that both the packaging
# request and ``BatchUpdate`` read the same pair. ``batch_packaging`` imports
# ``Batch`` from ``batches``, so the constants cannot live in the former
# without making that import circular, and a second copy is how two bounds
# that are meant to be the same drift apart.
MIN_TEMP_C = -10.0
MAX_TEMP_C = 50.0

# The tasting rating scale (#368 T7d; design note 2.4 and 3.2).
#
# **0-100, not 1-5.** That is the scale Brewfather stored and the scale the
# ratings on the original install are on, so a 1-5 scale would have meant
# rescaling the brewer's judgements to invent precision they never gave.
#
# The floor is **1, not 0**, and that is the whole point of having the pair as
# constants: on a 0-100 scale a stored 0 cannot be told apart from "never
# rated", and the house rule is that a missing value is never shown as 0. NULL
# is the one representation of unrated. The pair is read by the ``batches``
# CHECK, the ``0067`` migration that creates it, the ``BatchUpdate`` bound that
# turns a 0 into a 422, and the ``0068`` backfill that skips the one live row
# whose Brewfather rating is 0 -- four places that have to agree.
TASTE_RATING_MIN = 1
TASTE_RATING_MAX = 100

# The Tasting Journal (``0106``): would I drink it again, and what a photo
# shows. Next to the CHECKs that ``tastings`` and ``tasting_photos`` make of
# them, so the model, the migration and the request schemas read one list.
DRINK_AGAIN = ("yes", "maybe", "no")
DRINK_AGAIN_LENGTH = 8
PHOTO_KINDS = ("bottle", "label", "tap_list", "other")
PHOTO_KIND_LENGTH = 16


def nullable_in_list(column: str, values) -> str:
    """``col IS NULL OR col IN (...)`` -- the shape every packaging CHECK takes.

    Lives here so the ``batches`` model and the ``0064`` migration that creates
    the constraints render identical SQL from one definition, the same way
    ``ck_batches_status`` is generated from ``BatchStatus``.

    The ``IS NULL`` arm is spelled out rather than left to SQL's "``NULL IN
    (...)`` is unknown, and an unknown CHECK passes": these columns are
    nullable on purpose -- 33 of 34 live batches will never have most of them
    -- so the intent belongs in the constraint rather than in three-valued
    logic a reader has to recall.
    """
    in_list = ", ".join("'{v}'".format(v=value) for value in values)
    return "{c} IS NULL OR {c} IN ({v})".format(c=column, v=in_list)


def in_list(column: str, values) -> str:
    """``col IN (...)`` -- the CHECK for a NOT NULL column with a closed set.

    The sibling of :func:`nullable_in_list` for a column that always has a
    value (``beverage_type``): rendered identically by the models and by the
    migration that creates the constraints.
    """
    in_list_sql = ", ".join("'{v}'".format(v=value) for value in values)
    return "{c} IN ({v})".format(c=column, v=in_list_sql)


def nullable_between(column: str, low, high) -> str:
    """``col IS NULL OR (col >= low AND col <= high)`` -- the numeric sibling.

    The same contract as :func:`nullable_in_list`, for a closed *range* rather
    than a closed set: one definition rendered identically by the ``batches``
    model and by the migration that creates the constraint, with the ``IS
    NULL`` arm spelled out rather than left to three-valued logic.

    Written as two comparisons rather than ``BETWEEN`` because SQLite's
    ``BETWEEN`` and PostgreSQL's agree today but the pair of inequalities needs
    no reader to check that they do.
    """
    return "{c} IS NULL OR ({c} >= {lo} AND {c} <= {hi})".format(
        c=column, lo=low, hi=high
    )
