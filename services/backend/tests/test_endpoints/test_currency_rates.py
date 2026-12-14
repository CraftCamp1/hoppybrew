"""Exchange rates come from the server, cached, and only when asked (#639).

The recipe, products and inventory pages used to have every visitor's browser
call ``api.exchangerate-api.com``. Now the browser asks ``GET
/currency/rates`` for the currencies it converts between, and the server asks
the ECB once a day per currency. What is proved here, with the ECB replaced by
an ``httpx.MockTransport`` so no test reaches the network:

- nothing is fetched when only EUR (the base) or unknown codes are asked for;
- a rate is read from the ECB's answer as units per EUR, asking for the latest
  observation only, and cached: the second request does not reach the ECB;
- an ECB failure is soft: the answer leaves that currency out (the page keeps
  its built-in rate), and the ECB is not asked again for an hour.
"""

import httpx
import pytest

from Services import currency_service
from Services.currency_service import CurrencyService


def _ecb_answer(per_eur: float) -> dict:
    """The part of the ECB's SDMX-JSON answer the service reads."""
    return {
        "dataSets": [
            {"series": {"0:0:0:0:0": {"observations": {"0": [per_eur, 0, 0]}}}}
        ]
    }


class FakeEcb:
    """Answers like the ECB and records what it was asked."""

    def __init__(self, rates=None, status=200, fail=False):
        self.rates = rates or {}
        self.status = status
        self.fail = fail
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail:
            raise httpx.ConnectError("no route to the ECB", request=request)
        currency = request.url.path.split("/")[-1].split(".")[1]
        if self.status != 200 or currency not in self.rates:
            return httpx.Response(self.status if self.status != 200 else 404)
        return httpx.Response(200, json=_ecb_answer(self.rates[currency]))

    @property
    def asked(self) -> list[str]:
        return [r.url.path.split("/")[-1].split(".")[1] for r in self.requests]


@pytest.fixture()
def ecb(monkeypatch):
    """Put a service talking to a fake ECB behind the endpoint."""

    def install(**kwargs) -> FakeEcb:
        fake = FakeEcb(**kwargs)
        service = CurrencyService(transport=httpx.MockTransport(fake))
        monkeypatch.setattr(currency_service, "_currency_service", service)
        return fake

    return install


def test_only_eur_or_unknown_codes_fetch_nothing(client, ecb):
    fake = ecb(rates={"CZK": 24.495})

    for query in ("", "?currencies=EUR", "?currencies=EUR,XXX,../../etc", "?currencies=eur"):
        response = client.get(f"/currency/rates{query}")
        assert response.status_code == 200, response.text
        assert response.json() == {"base": "EUR", "rates": {}}

    assert fake.requests == []


def test_a_rate_is_units_per_eur_from_the_latest_ecb_day_and_is_cached(client, ecb):
    fake = ecb(rates={"CZK": 24.495, "DKK": 7.4612})

    response = client.get("/currency/rates?currencies=CZK, dkk")
    assert response.status_code == 200, response.text
    assert response.json() == {"base": "EUR", "rates": {"CZK": 24.495, "DKK": 7.4612}}
    assert sorted(fake.asked) == ["CZK", "DKK"]
    # The latest day only, not the series since 1999 (about 1 MB a currency).
    assert all(r.url.params.get("lastNObservations") == "1" for r in fake.requests)
    assert all(r.url.host == "data-api.ecb.europa.eu" for r in fake.requests)

    again = client.get("/currency/rates?currencies=CZK,DKK")
    assert again.json()["rates"] == {"CZK": 24.495, "DKK": 7.4612}
    assert len(fake.requests) == 2, "the second answer came from the cache"


@pytest.mark.parametrize("kwargs", [{"fail": True}, {"status": 503}])
def test_an_ecb_failure_leaves_the_rate_out_and_is_not_retried_at_once(client, ecb, kwargs):
    fake = ecb(**kwargs)

    response = client.get("/currency/rates?currencies=CZK")
    assert response.status_code == 200, response.text
    assert response.json() == {"base": "EUR", "rates": {}}

    client.get("/currency/rates?currencies=CZK")
    assert fake.asked == ["CZK"], "a failed lookup waits before asking again"


def test_a_failed_lookup_is_asked_again_after_the_backoff(monkeypatch):
    fake = FakeEcb(fail=True)
    service = CurrencyService(transport=httpx.MockTransport(fake))
    now = [1000.0]
    monkeypatch.setattr(currency_service.time, "monotonic", lambda: now[0])

    assert service.rates_per_eur(["CZK"]) == {}
    now[0] += currency_service.FAILURE_BACKOFF_SECONDS + 1
    fake.fail = False
    fake.rates = {"CZK": 25.0}
    assert service.rates_per_eur(["CZK"]) == {"CZK": 25.0}
    assert fake.asked == ["CZK", "CZK"]


def test_conversion_for_imports_still_falls_back_to_the_default_rate():
    """``convert`` (the supplier import) keeps its fixed rate when the ECB fails."""
    service = CurrencyService(transport=httpx.MockTransport(FakeEcb(fail=True)))
    assert service.convert(100, "CZK", "EUR") == 100 * currency_service.DEFAULT_RATES["CZK"]
