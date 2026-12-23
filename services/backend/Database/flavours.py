"""The flavours a tasting may name (``tastings.flavours``), and how strong.

Only the keys. What a flavour is called, what it is like and what to do about
it is the frontend's (``services/nuxt3-shadcn/lib/flavours/data.ts``): no
endpoint sends any of it. ``tests/fixtures/flavour_keys_contract.json`` holds
the two lists together, so a flavour added on one side only fails a test.

A key is stored with tastings, so one is **never renamed or removed**; the name
the brewer sees can change freely.
"""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, Iterable, List, Tuple

# In the order of the wheel.
FLAVOUR_KEYS: Tuple[str, ...] = (
    "fresh-bread",
    "cracker",
    "biscuit",
    "porridge",
    "rye",
    "toast",
    "nuts",
    "caramel",
    "raisin",
    "chocolate",
    "coffee",
    "burnt-toast",
    "campfire",
    "honey",
    "treacle",
    "red-fruit",
    "coriander",
    "baking-spice",
    "fresh-apple",
    "baked-apple",
    "sharp-apple",
    "apple-skin",
    "perry",
    "grapefruit",
    "orange",
    "lemon",
    "tropical",
    "peach",
    "berries",
    "blackcurrant-leaf",
    "pine",
    "flowers",
    "herbs",
    "earth",
    "onion",
    "bitter",
    "banana",
    "ripe-apple",
    "bubblegum",
    "clove",
    "pepper",
    "tart",
    "farmyard",
    "butter",
    "green-apple",
    "rotten-egg",
    "struck-match",
    "yeasty",
    "meaty",
    "nail-polish",
    "hot-alcohol",
    "soapy",
    "goaty",
    "cheesy",
    "sick",
    "cardboard",
    "skunk",
    "musty",
    "sweetcorn",
    "grassy",
    "plaster",
    "medicine",
    "metal",
    "sour-infection",
    "vinegar",
    "ropy",
    "mouse",
    "geranium",
    "dry-tea",
    "harsh-bitter",
    "stony",
    "salty",
    "chalky",
    "warming",
    "spirits",
    "sherry",
    "oak",
    "vanilla",
    "coconut",
    "thin",
    "full",
    "silky",
    "flat",
    "overfizzy",
    "crisp",
    "sticky-sweet",
)
KNOWN_FLAVOURS: FrozenSet[str] = frozenset(FLAVOUR_KEYS)

# A tasting names what stands out; nobody finds thirty things in one glass.
# The bound keeps a script from storing a book in the column.
TASTE_FLAVOURS_MAX = 30


def readable_flavours(value: Any) -> List[str]:
    """The stored keys as far as they can be read; never an error.

    The column is JSON and may hold something no write schema saw: a key of a
    newer HoppyBrew after going back a version, or a value written in SQL.
    ``GET /batches`` serialises every batch, so one bad row must not take the
    list down. An unknown key is kept -- the page shows it by its words --
    and anything that is not a string is left out.
    """
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(key for key in value if isinstance(key, str) and key))


# How strong a tasted flavour was. None when the taster did not say.
STRENGTHS: Dict[int, str] = {1: "hint", 2: "clear", 3: "strong"}


def readable_tasted_flavours(value: Any) -> List[Dict[str, Any]]:
    """``tastings.flavours`` as ``[{"key", "strength"}]``; never an error.

    Tolerant like :func:`readable_flavours`, for the same reason. A bare key is
    a flavour without a strength, and a strength nobody knows is no strength.
    """
    if not isinstance(value, list):
        return []
    found: Dict[str, Dict[str, Any]] = {}
    for item in value:
        key, strength = (
            (item.get("key"), item.get("strength")) if isinstance(item, dict) else (item, None)
        )
        if not isinstance(key, str) or not key or key in found:
            continue
        known = type(strength) is int and strength in STRENGTHS
        found[key] = {"key": key, "strength": strength if known else None}
    return list(found.values())


def unknown_flavours(sent: Iterable[str], stored: Iterable[str]) -> List[str]:
    """The keys a write may not store.

    A key nobody knows is refused, except one that is ``stored`` already: it
    was written by a newer HoppyBrew, and refusing it would make that tasting
    impossible to edit without losing it.
    """
    return [key for key in sent if key not in KNOWN_FLAVOURS and key not in stored]
