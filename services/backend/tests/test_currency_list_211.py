"""USD and CHF on the app's currency list (2.1.1): the server can convert
every currency the app offers, with a fixed rate when the ECB is out of reach,
and a scraped price in any of them is valid."""

from decimal import Decimal

import httpx

from Services import currency_service
from Services.currency_service import CurrencyService
from Services.scraper_validation import ScraperDataValidator

APP_CURRENCIES = {"EUR", "USD", "GBP", "CHF", "CZK", "PLN", "SEK", "NOK", "DKK", "HUF"}


def _offline():
    def refuse(request):
        raise httpx.ConnectError("offline", request=request)

    return CurrencyService(transport=httpx.MockTransport(refuse))


def test_every_live_currency_has_a_fallback_rate():
    assert currency_service.LIVE_RATE_CURRENCIES <= set(currency_service.DEFAULT_RATES)


def test_usd_and_chf_convert_without_the_ecb():
    service = _offline()
    for code in ("USD", "CHF"):
        rate = service.get_rate(code, "EUR")
        assert rate == currency_service.DEFAULT_RATES[code]
        assert rate != Decimal("1.0000")


def test_a_scraped_price_in_any_app_currency_is_valid():
    assert APP_CURRENCIES <= ScraperDataValidator.VALID_CURRENCIES
