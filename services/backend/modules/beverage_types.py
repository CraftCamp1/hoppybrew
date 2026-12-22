"""What the server knows about each beverage type (docs/beverage-types.md).

A recipe and a batch each say what they make in ``beverage_type``, one of
``Database.enums.BEVERAGE_TYPES``. The batch itself is the same for every
drink -- the same phases, the same fermentation tracking, the same packaging
and conditioning -- and what differs is the process around it: beer is
mashed and boiled, cider is made from juice and may be stabilised and
back-sweetened.

That difference is data, here: each type lists its process steps in the order
they happen, with the batch phase each belongs to, whether it can be skipped
and how long to wait after it. Adding a drink is a value in
``BEVERAGE_TYPES``, an entry here and an entry in the frontend's
``lib/beverageTypes.ts``; ``tests/fixtures/beverage_types_contract.json`` is
the one list both sides' tests are held to, so the two cannot disagree about
which types and steps exist.

The frontend's definition holds what only a screen needs (icons, which cards
and figures show). This one holds what the server needs: the labels, the
step keys a batch of each type may record (``modules/batch_steps.py``), what
the task for a step's wait is called, and whether the drink starts as wort --
which decides whether a batch has an efficiency, a bitterness and a colour to
work out (``modules/brew_losses.py``, ``modules/as_brewed.py``).

Pure data: nothing here reads the database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from Database.enums import BEVERAGE_TYPES, DEFAULT_BEVERAGE_TYPE, BatchStatus

#: The batch phases a process step can belong to.
STEP_PHASES = (BatchStatus.BREWING.value, BatchStatus.FERMENTING.value)


@dataclass(frozen=True)
class ProcessStep:
    """One step of making a drink, inside one of the batch's phases."""

    key: str
    #: The batch status the step is worked in (one of :data:`STEP_PHASES`).
    phase: str
    #: A step a brewer may leave out (treating the must, back-sweetening).
    optional: bool = False
    #: How long to wait after the step before going on, when it has a wait.
    wait_hours: Optional[float] = None
    #: What the step is called, on the timeline note recording it.
    label: str = ""
    #: The title of the Brew Schedule task that says the wait is over.
    wait_task_title: Optional[str] = None


@dataclass(frozen=True)
class BeverageTypeDefinition:
    key: str
    label: str
    steps: Tuple[ProcessStep, ...]
    #: The drink starts as wort, mashed (or dissolved) and boiled, so a batch
    #: of it has a mash and a brewhouse efficiency, a bitterness and a colour.
    #: Juice has none of them.
    wort: bool = True

    @property
    def step_keys(self) -> Tuple[str, ...]:
        return tuple(step.key for step in self.steps)

    def step(self, key: str) -> Optional[ProcessStep]:
        """The step called ``key``, or None when this type has none."""
        for step in self.steps:
            if step.key == key:
                return step
        return None


_BREWING = BatchStatus.BREWING.value
_FERMENTING = BatchStatus.FERMENTING.value

#: One entry per value of ``BEVERAGE_TYPES``, in that order.
BEVERAGE_TYPE_DEFINITIONS: Dict[str, BeverageTypeDefinition] = {
    "beer": BeverageTypeDefinition(
        key="beer",
        label="Beer",
        # The guided brew day's cards (``BREW_DAY_PHASES`` in the frontend's
        # ``composables/brewDay.ts``).
        steps=(
            ProcessStep("init", _BREWING, label="Initialization"),
            ProcessStep("mashing", _BREWING, label="Mashing"),
            ProcessStep("boil", _BREWING, label="Boil"),
            ProcessStep("chilling", _BREWING, label="Chilling"),
            ProcessStep("cleaning", _BREWING, label="Cleaning"),
        ),
    ),
    "cider": BeverageTypeDefinition(
        key="cider",
        label="Cider",
        wort=False,
        steps=(
            ProcessStep("prepare_must", _BREWING, label="Prepare must"),
            # Campden on unpasteurised juice, then about a day before the
            # yeast goes in.
            ProcessStep(
                "treat_must", _BREWING, optional=True, wait_hours=24,
                label="Treat must",
                wait_task_title="Campden wait over: pitch the yeast",
            ),
            ProcessStep("pitch", _BREWING, label="Pitch yeast"),
            ProcessStep("cleaning", _BREWING, label="Cleaning"),
            # After fermentation, before or after the cider is kegged.
            ProcessStep(
                "stabilise", _FERMENTING, optional=True, wait_hours=24,
                label="Stabilise",
                wait_task_title="Stabiliser wait over: back-sweeten or package",
            ),
            ProcessStep("back_sweeten", _FERMENTING, optional=True, label="Back-sweeten"),
        ),
    ),
}


#: Words in a style guideline's category heading ("Cider Styles") that make
#: the styles under it cider styles. Lower case; matched anywhere in it.
#: Migration ``0099_cider_recipes`` tags the styles already stored with the
#: same words.
CIDER_STYLE_HEADING_WORDS = ("cider", "perry")


def style_beverage_type(heading: Optional[str]) -> str:
    """The beverage type of a style, from the category heading it came under.

    Guideline sources group their styles under headings; the World Beer Cup's
    "Cider Styles" is the one that is not beer. A style with no heading, or
    any other, is a beer style.
    """
    text = (heading or "").lower()
    if any(word in text for word in CIDER_STYLE_HEADING_WORDS):
        return "cider"
    return DEFAULT_BEVERAGE_TYPE


def is_beverage_type(value: object) -> bool:
    return isinstance(value, str) and value in BEVERAGE_TYPES


def definition(beverage_type: Optional[str]) -> BeverageTypeDefinition:
    """The definition of ``beverage_type``; the default type's for none.

    An unknown value raises ``KeyError``: the columns' CHECK constraints and
    the request schemas keep one from getting this far.
    """
    return BEVERAGE_TYPE_DEFINITIONS[beverage_type or DEFAULT_BEVERAGE_TYPE]


def step_keys(beverage_type: Optional[str]) -> Tuple[str, ...]:
    """The process step keys a batch of this type has, in order."""
    return definition(beverage_type).step_keys


def is_wort_based(beverage_type: Optional[str]) -> bool:
    """Whether a drink of this type starts as wort; see ``BeverageTypeDefinition.wort``.

    No type, or one this server does not know (a row from a newer release),
    is read as the default type: a figure is never dropped on a guess.
    """
    if not is_beverage_type(beverage_type):
        beverage_type = DEFAULT_BEVERAGE_TYPE
    return definition(beverage_type).wort


__all__ = [
    "BEVERAGE_TYPE_DEFINITIONS",
    "BeverageTypeDefinition",
    "ProcessStep",
    "STEP_PHASES",
    "definition",
    "is_beverage_type",
    "is_wort_based",
    "step_keys",
]
