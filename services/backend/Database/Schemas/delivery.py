"""What a shop charges for a parcel, as a person read it on the shop's page."""

from __future__ import annotations

import re
from typing import Annotated, Any, List, Optional

from pydantic import AfterValidator, BaseModel, Field, ValidationError, model_validator

from Database.Schemas.strict_input import WriteModel


_COUNTRY = re.compile(r"[A-Z]{2}")


def _country_codes(codes: List[str]) -> List[str]:
    tidy = list(dict.fromkeys(code.strip().upper() for code in codes))
    if not all(_COUNTRY.fullmatch(code) for code in tidy):
        raise ValueError("A country is a code of two letters, such as SK.")
    return tidy


#: The countries a shop delivers to: two-letter codes, each once.
Countries = Annotated[List[str], Field(max_length=300), AfterValidator(_country_codes)]


def readable_countries(stored: Any) -> Optional[List[str]]:
    """What is stored, or None: a read must never fail on it."""
    if not isinstance(stored, list) or not all(isinstance(code, str) for code in stored):
        return None
    try:
        return _country_codes(stored)
    except ValueError:
        return None


class DeliveryTier(WriteModel):
    """A parcel up to this weight costs this much; no weight is "any heavier"."""

    up_to_kg: Optional[float] = Field(None, gt=0, le=10000)
    price: float = Field(..., ge=0, le=1000000)


class DeliveryTerms(WriteModel):
    """What a shop charges to send a parcel here, in the shop's own currency."""

    tiers: List[DeliveryTier] = Field(..., min_length=1, max_length=20)
    #: Goods worth this much are sent for nothing.
    free_from: Optional[float] = Field(None, gt=0, le=1000000)
    #: Some shops send only so much malt.
    malt_max_kg: Optional[float] = Field(None, gt=0, le=10000)

    @model_validator(mode="after")
    def _lightest_first(self):
        weights = [tier.up_to_kg for tier in self.tiers]
        if len(set(weights)) != len(weights):
            raise ValueError("Two delivery prices have the same weight.")
        self.tiers.sort(key=lambda tier: float("inf") if tier.up_to_kg is None else tier.up_to_kg)
        return self


class DeliveryPrice(BaseModel):
    """One row of :class:`Delivery`."""

    up_to_kg: Optional[float] = None
    price: float


class Delivery(BaseModel):
    """:class:`DeliveryTerms` as an answer gives them."""

    tiers: List[DeliveryPrice]
    free_from: Optional[float] = None
    malt_max_kg: Optional[float] = None

    @classmethod
    def of(cls, stored: Any) -> Optional["Delivery"]:
        """What is stored, or None: a read must never fail on it."""
        if not isinstance(stored, dict):
            return None
        try:
            return cls.model_validate(DeliveryTerms.model_validate(stored).model_dump())
        except ValidationError:
            return None
