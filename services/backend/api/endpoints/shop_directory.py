"""The public list of shops by country (``modules/shop_directory.py``)."""

from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from modules import shop_directory
from modules.shop_directory import ListedShop

router = APIRouter()


class ShopDirectory(BaseModel):
    # fresh | cached: the address did not answer, this is the last copy |
    # unavailable: nor is there a copy | off
    status: Literal["fresh", "cached", "unavailable", "off"]
    fetched_at: Optional[datetime] = None
    shops: List[ListedShop]


@router.get("/shop-directory", response_model=ShopDirectory)
def list_listed_shops():
    """Shops for home brewers, by name. Asks the server at most once an hour."""
    return shop_directory.list_shops()
