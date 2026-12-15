"""
Currency Conversion Service

Handles currency conversion for supplier product prices.
Uses European Central Bank rates as primary source.
"""

from logger_config import get_logger
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Iterable, Optional
import time
import httpx

logger = get_logger(__name__)


# Default conversion rates (fallback when API unavailable)
# Updated: December 2024
DEFAULT_RATES: Dict[str, Decimal] = {
    "EUR": Decimal("1.0000"),
    "CZK": Decimal("0.0396"),  # 1 CZK ≈ 0.0396 EUR (approx 25.25 CZK/EUR)
    "USD": Decimal("0.9300"),  # 1 USD ≈ 0.93 EUR
    "GBP": Decimal("1.1800"),  # 1 GBP ≈ 1.18 EUR
    "PLN": Decimal("0.2330"),  # 1 PLN ≈ 0.233 EUR
    "HUF": Decimal("0.0026"),  # 1 HUF ≈ 0.0026 EUR
    # The rest of the app's currency list (2.1.1), so a price in one of them
    # is not taken 1:1 while the ECB cannot be reached.
    "CHF": Decimal("1.0600"),  # 1 CHF ≈ 1.06 EUR
    "DKK": Decimal("0.1340"),  # 1 DKK ≈ 0.134 EUR (pegged)
    "SEK": Decimal("0.0890"),  # 1 SEK ≈ 0.089 EUR
    "NOK": Decimal("0.0850"),  # 1 NOK ≈ 0.085 EUR
    "SKK": Decimal("0.0332"),  # Legacy Slovak Koruna (rarely used)
}

# ECB exchange rate API endpoint
ECB_API_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.{currency}.EUR.SP00.A"
# Only the latest day: without it the ECB answers the whole series since 1999
# (about 1 MB per currency).
ECB_PARAMS = {"lastNObservations": "1"}
ECB_TIMEOUT_SECONDS = 5.0
# After a failed lookup, how long to use the fallback before asking again, so
# an ECB outage costs one timeout an hour rather than one per page view.
FAILURE_BACKOFF_SECONDS = 60 * 60

# The currencies the app shows and enters prices in (frontend
# SUPPORTED_CURRENCIES), plus USD. ``rates_per_eur`` asks the ECB for these
# only, so a caller cannot make the server fetch arbitrary series.
LIVE_RATE_CURRENCIES = frozenset(
    {"GBP", "CZK", "DKK", "SEK", "NOK", "PLN", "HUF", "CHF", "USD"}
)


class CurrencyService:
    """
    Currency conversion service with ECB rate support.

    Features:
    - Caches exchange rates to minimize API calls
    - Falls back to default rates when API unavailable
    - Supports common brewing supplier currencies (EUR, CZK, USD, GBP)
    """

    def __init__(
        self,
        cache_duration_hours: int = 24,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        """
        Initialize currency service.

        Args:
            cache_duration_hours: How long to cache exchange rates
            transport: httpx transport for the ECB requests (tests)
        """
        # Ages are measured on the monotonic clock: the cache lives in memory
        # only and is never compared with a stored time.
        self._cache: Dict[str, tuple[Decimal, float]] = {}
        self._failed: Dict[str, float] = {}
        self._cache_duration = cache_duration_hours * 3600
        self._rates = DEFAULT_RATES.copy()
        self._transport = transport

    def get_rate(self, from_currency: str, to_currency: str = "EUR") -> Decimal:
        """
        Get exchange rate between currencies.

        Args:
            from_currency: Source currency code (e.g., "CZK")
            to_currency: Target currency code (default "EUR")

        Returns:
            Exchange rate as Decimal
        """
        from_currency = from_currency.upper()
        to_currency = to_currency.upper()

        # Same currency = no conversion
        if from_currency == to_currency:
            return Decimal("1.0000")

        # Try to get fresh rate from cache or API
        rate = self._get_cached_rate(from_currency)

        if rate is None:
            # Try ECB API
            rate = self._fetch_ecb_rate(from_currency)

        if rate is None:
            # Fall back to default rates
            rate = self._rates.get(from_currency)
            if rate is None:
                logger.warning(
                    f"Unknown currency {from_currency}, using 1:1 rate"
                )
                return Decimal("1.0000")

        # If converting to non-EUR, need additional calculation
        if to_currency != "EUR":
            target_rate = self.get_rate(to_currency, "EUR")
            if target_rate > 0:
                rate = rate / target_rate

        return rate

    def convert(
        self,
        amount: Decimal | float | int,
        from_currency: str,
        to_currency: str = "EUR",
        round_places: int = 2
    ) -> Decimal:
        """
        Convert amount from one currency to another.

        Args:
            amount: Amount to convert
            from_currency: Source currency code
            to_currency: Target currency code (default EUR)
            round_places: Decimal places to round to

        Returns:
            Converted amount as Decimal
        """
        if isinstance(amount, (int, float)):
            amount = Decimal(str(amount))

        rate = self.get_rate(from_currency, to_currency)
        result = amount * rate

        # Round to specified decimal places
        return result.quantize(
            Decimal(f"0.{'0' * round_places}"),
            rounding=ROUND_HALF_UP
        )

    def convert_product_price(
        self,
        product: Dict,
        target_currency: str = "EUR"
    ) -> Dict:
        """
        Convert a product's price to target currency.

        Modifies the product dict in-place and adds:
        - price_original: Original price
        - currency_original: Original currency
        - price: Converted price
        - currency: Target currency

        Args:
            product: Product dictionary with 'price' and 'currency' keys
            target_currency: Target currency code

        Returns:
            Modified product dictionary
        """
        price = product.get("price")
        currency = product.get("currency", "EUR")

        if price is None:
            return product

        # Store original values
        product["price_original"] = price
        product["currency_original"] = currency

        # Convert if needed
        if currency.upper() != target_currency.upper():
            try:
                converted = self.convert(price, currency, target_currency)
                product["price"] = float(converted)
                product["currency"] = target_currency.upper()
                logger.debug(
                    f"Converted {price} {currency} -> {converted} {target_currency}"
                )
            except Exception as e:
                logger.error(f"Currency conversion failed: {e}")
        else:
            product["currency"] = target_currency.upper()

        return product

    def _get_cached_rate(self, currency: str) -> Optional[Decimal]:
        """Get rate from cache if not expired."""
        if currency in self._cache:
            rate, fetched_at = self._cache[currency]
            if time.monotonic() - fetched_at < self._cache_duration:
                return rate
        return None

    def _fetch_ecb_rate(self, currency: str) -> Optional[Decimal]:
        """Fetch exchange rate from ECB API.

        A failure is remembered for ``FAILURE_BACKOFF_SECONDS``; until then
        this answers ``None`` without asking again.
        """
        failed_at = self._failed.get(currency)
        if failed_at is not None:
            if time.monotonic() - failed_at < FAILURE_BACKOFF_SECONDS:
                return None
            del self._failed[currency]
        try:
            # ECB provides rates as X currency per 1 EUR
            # We need to invert for our use case (1 X = ? EUR)
            url = ECB_API_URL.format(currency=currency)

            with httpx.Client(
                timeout=ECB_TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = client.get(
                    url,
                    params=ECB_PARAMS,
                    headers={"Accept": "application/json"}
                )

                if response.status_code == 200:
                    data = response.json()
                    # Navigate ECB SDMX JSON structure
                    # DataSet -> Series -> Obs -> value
                    observations = data.get("dataSets", [{}])[0].get(
                        "series", {}
                    ).get("0:0:0:0:0", {}).get("observations", {})

                    if observations:
                        # Get latest observation
                        latest_key = max(observations.keys(), key=int)
                        rate_per_eur = Decimal(
                            str(observations[latest_key][0]))
                        # Invert: 1 currency = 1/rate EUR
                        rate = Decimal("1") / rate_per_eur

                        # Cache the rate
                        self._cache[currency] = (rate, time.monotonic())
                        logger.info(
                            f"Fetched ECB rate: 1 {currency} = {rate:.4f} EUR"
                        )
                        return rate

                logger.warning(
                    f"ECB API gave no rate for {currency} "
                    f"(HTTP {response.status_code})"
                )

        except Exception as e:
            logger.warning(f"ECB API request failed for {currency}: {e}")

        self._failed[currency] = time.monotonic()
        return None

    def rates_per_eur(self, currencies: Iterable[str]) -> Dict[str, float]:
        """Current ECB rates as units of each currency per 1 EUR.

        The shape the frontend converts with (``CZK: 24.5``). Only currencies in
        ``LIVE_RATE_CURRENCIES`` are looked up, each from the cache or else from
        the ECB; one the ECB could not give is left out rather than answered
        with a stale default, so the caller keeps its own fallback for it. EUR
        is the base and never asked for.
        """
        rates: Dict[str, float] = {}
        for code in sorted({c.strip().upper() for c in currencies}):
            if code not in LIVE_RATE_CURRENCIES:
                continue
            rate = self._get_cached_rate(code) or self._fetch_ecb_rate(code)
            if rate:
                rates[code] = float(round(Decimal("1") / rate, 6))
        return rates

    def update_default_rates(self, rates: Dict[str, float]) -> None:
        """
        Update default fallback rates.

        Args:
            rates: Dictionary of currency code to EUR rate
        """
        for currency, rate in rates.items():
            self._rates[currency.upper()] = Decimal(str(rate))

    def get_supported_currencies(self) -> list[str]:
        """Get list of supported currency codes."""
        return list(self._rates.keys())


# Singleton instance for app-wide use
_currency_service: Optional[CurrencyService] = None


def get_currency_service() -> CurrencyService:
    """Get or create the currency service singleton."""
    global _currency_service
    if _currency_service is None:
        _currency_service = CurrencyService()
    return _currency_service
