"""Shared annotated number types for the ingredient/profile schemas.

Issue #221 turned the ``inventory`` columns from text into ``Float``. Clients
that predate that change send an empty string for "no value" -- the BeerXML
import dialog did exactly that for any hop whose XML had no INVENTORY element --
and plain ``Optional[float]`` rejects ``""`` with a ``float_parsing`` error.
``BlankableFloat`` reads a blank or whitespace-only string as ``None`` so an
older cached frontend cannot 422 an import, while every real value still goes
through Pydantic's normal float parsing.
"""

from typing import Annotated, Optional

from pydantic import BeforeValidator


def _blank_to_none(value):
    """Treat an empty or whitespace-only string as "no value"."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


BlankableFloat = Annotated[Optional[float], BeforeValidator(_blank_to_none)]
