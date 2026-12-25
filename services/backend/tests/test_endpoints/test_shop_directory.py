"""The public list of shops: what it takes from a file it does not trust."""

import copy

import pytest
import requests

from config import settings
from modules import shared_recipes as library
from shared_recipes_site import BASE, Site

SHOP = {
    "name": "Example Brew Shop", "website_url": "https://shop.example", "country_code": "SK",
    "currency": "EUR", "delivers_to": ["SK", "CZ"],
    "delivery": {"SK": {"tiers": [{"up_to_kg": 30, "price": 7.5}, {"up_to_kg": 10, "price": 5.4}]}},
    "checked": "2026-12-25",
}


@pytest.fixture
def site(monkeypatch):
    site = Site()
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", BASE)
    monkeypatch.setattr(library, "_http_get", site.get)
    library.clear_cache()
    yield site
    library.clear_cache()


def _listed(client, site, *shops, version=1):
    site.files["shops.json"] = {"format_version": version, "shops": list(shops)}
    library.clear_cache()
    answer = client.get("/shop-directory")
    assert answer.status_code == 200
    return answer.json()


def test_the_shops_come_by_name_with_their_delivery(client, site):
    body = _listed(client, site, {**SHOP, "name": "Želiezko"}, {**SHOP, "name": "zebra"}, SHOP)
    assert body["status"] == "fresh" and body["fetched_at"]
    assert [shop["name"] for shop in body["shops"]] == ["Example Brew Shop", "zebra", "Želiezko"]
    first = body["shops"][0]
    assert first["delivers_to"] == ["SK", "CZ"] and first["checked"] == "2026-12-25"
    assert [tier["up_to_kg"] for tier in first["delivery"]["SK"]["tiers"]] == [10, 30]
    assert list(first["delivery"]) == ["SK"]


@pytest.mark.parametrize("change", [
    {"website_url": "http://shop.example"},
    {"website_url": "javascript:alert(1)"},
    {"website_url": "https://me:secret@shop.example"},
    {"website_url": "https://shop.example/?ref=1"},
    {"website_url": "https://shop.example:99999"},
    {"country_code": "Slovakia"},
    {"currency": "€"},
    {"delivers_to": []},
    {"delivers_to": ["EU+"]},
    {"name": "<b>Best shop</b>" * 9},
    {"name": None},
])
def test_an_entry_that_cannot_be_read_is_left_out(client, site, change):
    body = _listed(client, site, {**SHOP, **change}, {**SHOP, "name": "Good"})
    assert [shop["name"] for shop in body["shops"]] == ["Good"]


def test_a_bad_price_costs_only_that_price(client, site):
    shop = copy.deepcopy(SHOP)
    shop["delivery"]["CZ"] = {"tiers": [{"price": -1}]}
    assert list(_listed(client, site, shop)["shops"][0]["delivery"]) == ["SK"]
    assert _listed(client, site, {**SHOP, "delivery": "free"})["shops"][0]["delivery"] == {}


def test_what_a_later_version_adds_does_no_harm(client, site):
    assert len(_listed(client, site, {**SHOP, "catalogue": {"any": "thing"}})["shops"]) == 1
    assert _listed(client, site, SHOP, version=2)["status"] == "unavailable"


def test_without_the_list_the_page_still_answers(client, site, monkeypatch):
    # A collection that has no such file.
    assert client.get("/shop-directory").json() == {"status": "unavailable", "fetched_at": None, "shops": []}
    site.files["shops.json"] = {"format_version": 1, "shops": [SHOP]}
    library.clear_cache()
    assert client.get("/shop-directory").json()["status"] == "fresh"
    site.down = requests.ConnectionError("no network")
    monkeypatch.setattr(library, "FRESH_SECONDS", -1)
    body = client.get("/shop-directory").json()
    assert body["status"] == "cached" and len(body["shops"]) == 1
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", "")
    assert client.get("/shop-directory").json()["status"] == "off"
