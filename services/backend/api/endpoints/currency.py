"""Exchange rates for showing a price in another currency (#639).

The products and inventory pages show each price in the currency picked for
the app, converting from the one it was recorded in. The browser used to ask
``api.exchangerate-api.com`` for the rates on every page that converted, so
every visitor's browser called a third party. Now it asks here, and only for
the currencies it is actually converting between; the server asks the ECB,
caches each rate for a day and, when the ECB cannot be reached, answers
without that rate so the page keeps its built-in one (see
``Services/currency_service.py``).
"""

from typing import Dict

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from Services.currency_service import get_currency_service

router = APIRouter()


class ExchangeRates(BaseModel):
    """Units of each currency per 1 EUR; a currency with no live rate is left out."""

    base: str = "EUR"
    rates: Dict[str, float]

    model_config = ConfigDict(
        json_schema_extra={"example": {"base": "EUR", "rates": {"CZK": 24.495}}}
    )


@router.get(
    "/currency/rates",
    response_model=ExchangeRates,
    summary="Exchange rates against EUR",
)
def get_exchange_rates(
    currencies: str = Query(
        "",
        max_length=200,
        description="Comma-separated codes, e.g. CZK,DKK. EUR and unknown codes are ignored.",
    ),
) -> ExchangeRates:
    wanted = [code for code in currencies.split(",") if code.strip()]
    return ExchangeRates(rates=get_currency_service().rates_per_eur(wanted))
