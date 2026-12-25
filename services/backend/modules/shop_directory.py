"""Shops for home brewers, by country: a public list a new brewer starts from.

``shops.json`` lies beside the index of the shared recipes and is read the same
way, by the same code (``modules/shared_recipes.py``: https only, no redirect, a
size limit, kept for an hour, off when the shared recipes are off)::

    {"format_version": 1, "shops": [{
        "name": "Example Brew Shop", "website_url": "https://shop.example",
        "country_code": "SK", "currency": "EUR",
        "delivers_to": ["SK", "CZ"],
        "delivery": {"SK": {"tiers": [{"up_to_kg": 10, "price": 5.4}]}},
        "checked": "2026-12-25"}]}

It says where a shop is, where it delivers and what a parcel costs there, in the
shop's own currency. It has no product prices, and it is always shown by name:
nobody can be listed higher.

Nothing in it is trusted. An entry that cannot be read is left out and logged,
and so is one country's delivery price.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Dict, List, Optional
from urllib.parse import urlparse

from pydantic import (
    AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator,
)

from Database.Schemas.delivery import Countries, Delivery
from logger_config import get_logger
from modules import shared_recipes
from modules.shared_recipe_format import Text80

logger = get_logger(__name__)

FILE = "shops.json"
FORMAT_VERSION = 1
MAX_BYTES = 1024 * 1024
MAX_SHOPS = 2000

_Code = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


def _plain_address(address: str) -> str:
    parsed = urlparse(address)
    plain = (
        parsed.scheme == "https" and parsed.hostname and "." in parsed.hostname
        and parsed.username is None and parsed.password is None and parsed.port is None
        and not parsed.query and not parsed.fragment
        and address.isascii() and address.isprintable() and not set(address) & set(" \\\"'<>")
    )
    if not plain:
        raise ValueError("not a plain https address")
    return address


class ListedShop(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: Text80
    website_url: Annotated[str, Field(max_length=300), AfterValidator(_plain_address)]
    country_code: _Code
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    delivers_to: Annotated[Countries, Field(min_length=1)]
    #: What a parcel costs, by country. A country without one is not known.
    delivery: Dict[_Code, Delivery] = Field(default_factory=dict)
    #: The day somebody last read all this on the shop's own pages.
    checked: Optional[date] = None

    @field_validator("delivery", mode="before")
    @classmethod
    def _readable_prices(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return {}
        read = {code: Delivery.of(terms) for code, terms in value.items()}
        return {code: terms for code, terms in read.items() if terms}


def _parse(data: Any) -> List[ListedShop]:
    if not isinstance(data, dict) or not isinstance(data.get("shops"), list):
        raise ValueError("not a list of shops")
    version = data.get("format_version")
    if type(version) is not int or version != FORMAT_VERSION:
        raise ValueError(f"format {version!r}, this version reads {FORMAT_VERSION}")
    shops: List[ListedShop] = []
    for number, row in enumerate(data["shops"][:MAX_SHOPS], start=1):
        try:
            shops.append(ListedShop.model_validate(row))
        except ValidationError as exc:
            fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors()[:3])
            logger.warning("Shop list: entry %d is left out: %s", number, fields)
    return sorted(shops, key=lambda shop: shared_recipes.fold(shop.name))


def list_shops() -> Dict[str, Any]:
    """The shops, by name, with the state of the list. Never raises."""
    read = shared_recipes.read_beside(FILE, MAX_BYTES, _parse)
    return {"status": read.status, "fetched_at": read.fetched_at, "shops": read.entries}
