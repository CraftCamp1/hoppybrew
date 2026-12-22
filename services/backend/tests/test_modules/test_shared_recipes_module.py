"""``modules/shared_recipes.py``: fetching, the cache, the list and its states.

The network is a stand-in (``tests/shared_recipes_site.py``): nothing here
leaves the machine. The requests the module would make are recorded, so a test
can say what was sent.
"""

import json

import pytest
import requests

from config import DEFAULT_SHARED_RECIPES_URL, settings
from modules import shared_recipes as library
from shared_recipes_site import BASE, INDEX, Answer, Site
from utils.safe_fetch import BlockedURLError


class Clock:
    now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(library.time, "monotonic", clock.monotonic)
    return clock


@pytest.fixture
def site(monkeypatch, clock):
    site = Site()
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", BASE)
    monkeypatch.setattr(library, "_http_get", site.get)
    library.clear_cache()
    yield site
    library.clear_cache()


def names(**filters):
    return [entry.name for entry in library.list_recipes(**filters)["items"]]


# --- the address -------------------------------------------------------------


def test_the_default_address_is_the_projects_own():
    assert DEFAULT_SHARED_RECIPES_URL == "https://hoppybrew.github.io/recipes/"


@pytest.mark.parametrize("address", [
    "http://recipes.example.org/", "ftp://recipes.example.org/", "file:///etc/passwd",
    "//recipes.example.org/", "https://", "https://user:pass@recipes.example.org/",
    "https://recipes.example.org:8443/", "https://recipes.example.org/?a=b",
    "https://recipes.example.org/#x", "https://recipes.example.org/../x/",
    "https://recipes.example.org/a b/", "https://recipes.example.org:x/", "recipes",
])
def test_an_unusable_address_is_a_message_and_no_request(site, monkeypatch, address):
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", address)
    result = library.list_recipes()
    assert (result["status"], result["items"]) == ("unavailable", [])
    assert "HOPPYBREW_SHARED_RECIPES_URL" in result["message"]
    assert site.requests == []


def test_switched_off_makes_no_request(site, monkeypatch):
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", "")
    assert library.list_recipes()["status"] == "off"
    with pytest.raises(library.SharedRecipesOff):
        library.get_recipe("backyard-pale-ale")
    assert site.requests == []


# --- the request -------------------------------------------------------------


def test_the_request_goes_through_the_guard_without_redirects(site, monkeypatch):
    seen = {}

    def safe_get(url, **kwargs):
        seen.update(kwargs, url=url)
        return Answer(200, json.dumps(INDEX).encode())

    monkeypatch.undo()  # the module's own _http_get again
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", BASE)
    monkeypatch.setattr(library, "safe_get", safe_get)
    library.clear_cache()
    assert library.load_index().status == "fresh"
    assert seen["max_redirects"] == 0
    assert seen["stream"] is True
    assert max(seen["timeout"]) <= 10


def test_the_request_says_nothing_about_the_install(site):
    library.list_recipes()
    (url, headers), = site.requests
    assert url == BASE + "index.json"
    assert headers == {
        "User-Agent": "HoppyBrew (+https://github.com/hoppybrew/hoppybrew)",
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    }


@pytest.mark.parametrize("failure", [
    requests.ConnectionError("refused"), requests.Timeout("slow"), BlockedURLError("internal"),
    requests.exceptions.SSLError("certificate"), OSError("network"),
])
def test_unreachable_without_a_copy(site, failure):
    site.down = failure
    result = library.list_recipes()
    assert result["status"] == "unavailable"
    assert result["items"] == [] and result["fetched_at"] is None
    assert "cannot be reached" in result["message"]


@pytest.mark.parametrize("answer", [
    Answer(500, b"{}"), Answer(301, headers={"Location": "https://other.example/"}), Answer(404),
    Answer(200, b"<html>"), Answer(200, b"[]"), Answer(200, b'{"recipes": {}}'),
    Answer(200, b'{"format_version": 2, "recipes": []}'), Answer(200, b'{"recipes": []}'),
    Answer(200, b'{"format_version": 1, "recipes": [NaN]}'),
    Answer(200, b'{"a":' * 100000), Answer(200, b"\xff\xfe"), Answer(304),
    Answer(200, b"{}", {"Content-Encoding": "gzip"}),
    Answer(200, b"{}", {"Content-Length": str(10**9)}),
], ids=lambda a: f"{a.status_code} {a.body[:20]!r} {dict(a.headers)}")
def test_a_useless_answer_is_unreachable_too(site, answer):
    site.files["index.json"] = answer
    assert library.list_recipes()["status"] == "unavailable"
    assert answer.closed


def test_a_large_answer_is_cut_off_while_it_arrives(site):
    read = []

    class Endless(Answer):
        def iter_content(self, size):
            while True:
                read.append(size)
                yield b" " * size

    site.files["index.json"] = Endless(200)
    assert library.list_recipes()["status"] == "unavailable"
    assert sum(read) <= library.MAX_INDEX_BYTES + 16 * 1024


def test_a_slow_answer_is_cut_off(site, clock):
    class Trickle(Answer):
        def iter_content(self, size):
            while True:
                clock.now += 1
                yield b" "

    site.files["index.json"] = Trickle(200)
    assert library.list_recipes()["status"] == "unavailable"


# --- the cache ---------------------------------------------------------------


def test_a_copy_is_used_for_an_hour_and_then_checked(site, clock):
    first = library.list_recipes()
    clock.now += library.FRESH_SECONDS - 1
    library.list_recipes()
    assert len(site.requests) == 1

    clock.now += 2
    second = library.list_recipes()
    assert len(site.requests) == 2
    assert site.requests[1][1]["If-None-Match"].startswith('"')
    assert site.answers[1].status_code == 304
    assert [e.slug for e in second["items"]] == [e.slug for e in first["items"]]
    assert second["status"] == "fresh"
    assert second["fetched_at"] >= first["fetched_at"]


def test_a_changed_index_replaces_the_copy(site, clock):
    assert len(names()) == 5
    site.files["index.json"]["recipes"].pop()
    clock.now += library.FRESH_SECONDS + 1
    assert len(names()) == 4


def test_the_last_copy_is_used_when_the_address_does_not_answer(site, clock):
    fresh = library.list_recipes()
    site.down = requests.ConnectionError()
    clock.now += library.FRESH_SECONDS + 1
    cached = library.list_recipes()
    assert cached["status"] == "cached"
    assert cached["fetched_at"] == fresh["fetched_at"]
    assert "last copy" in cached["message"]
    assert len(cached["items"]) == 5

    # Left alone for a minute, then asked again.
    library.list_recipes()
    assert len(site.requests) == 2
    site.down = None
    clock.now += library.RETRY_SECONDS + 1
    assert library.list_recipes()["status"] == "fresh"


def test_a_failure_is_not_repeated_on_every_click(site, clock):
    site.down = requests.ConnectionError()
    for _ in range(5):
        assert library.list_recipes()["status"] == "unavailable"
    assert len(site.requests) == 1


def test_an_unusable_new_index_keeps_the_old_copy(site, clock):
    library.list_recipes()
    site.files["index.json"] = b"<html>maintenance</html>"
    clock.now += library.FRESH_SECONDS + 1
    result = library.list_recipes()
    assert (result["status"], len(result["items"])) == ("cached", 5)


def test_a_strange_etag_is_not_sent_back(site, clock):
    body = json.dumps(INDEX).encode()
    site.files["index.json"] = Answer(200, body, {"ETag": '"a"\r\nX-Evil: 1'})
    library.list_recipes()
    clock.now += library.FRESH_SECONDS + 1
    library.list_recipes()
    assert "If-None-Match" not in site.requests[1][1]


# --- the index ---------------------------------------------------------------


@pytest.mark.parametrize("change", [
    {"name": "<script>alert(1)</script>"}, {"name": None}, {"slug": "../secrets"}, {"slug": 5},
    {"path": "https://evil.example/x.json"}, {"path": "../../x.json"},
    {"path": "recipes/candle-light-tripel.json"}, {"beverage_type": "wine"},
    {"licence": "All rights reserved"}, {"og": "1.050"}, {"og": 9}, {"abv_percent": True},
    {"tags": "hoppy"}, {"style": "IPA"}, {"summary": "x" * 400}, {"ingredients": ["x"] * 500},
    {"slug": "candle-light-tripel", "path": "recipes/candle-light-tripel.json"},
], ids=str)
def test_one_bad_entry_does_not_break_the_list(site, change, caplog):
    entries = site.files["index.json"]["recipes"]
    entries.append({**entries[0], "slug": "broken", "path": "recipes/broken.json", **change})
    with caplog.at_level("WARNING"):
        result = library.list_recipes()
    assert (result["status"], len(result["items"])) == ("fresh", 5)
    assert "entry 6 of the index is skipped" in caplog.text
    assert "alert(1)" not in caplog.text and "evil.example" not in caplog.text


@pytest.mark.parametrize("junk", [None, 5, "x", [], {}])
def test_junk_in_the_list_is_skipped(site, junk):
    site.files["index.json"]["recipes"].insert(0, junk)
    assert len(names()) == 5


# --- list, search, sort ------------------------------------------------------


def test_filters_and_search(site):
    assert len(names(beverage_type="cider")) == 2
    assert names(search="cascade") == ["Backyard Pale Ale"]
    assert names(search="GINGER honey") == ["Warm Scarf Ginger Cider"]
    assert names(search="tripel", beverage_type="cider") == []
    assert names(style="belgian-style tripel") == ["Candle Light Tripel"]
    assert names(search="bjcp") == []
    result = library.list_recipes(beverage_type="cider")
    assert result["styles"] == ["Common Cider", "Spiced Cider"]
    assert result["total"] == 5
    assert result["beverage_types"] == ["beer", "cider"]


def test_search_ignores_case_and_accents(site):
    site.files["index.json"]["recipes"][0]["name"] = "Kölsch Übung"
    assert names(search="kolsch ubung") == ["Kölsch Übung"]


def test_sorting(site):
    site.files["index.json"]["recipes"][-1]["date_added"] = "2027-01-05"
    assert names(sort="newest")[0] == "Warm Scarf Ginger Cider"
    assert names(sort="name") == sorted(names())
    assert names(sort="abv_high")[0] == "Candle Light Tripel"
    assert names(sort="abv_low")[-1] == "Candle Light Tripel"
    assert names(sort="ibu_high")[0] == "Backyard Pale Ale"
    # A cider has neither an IBU nor a colour: last, not first.
    assert all("Cider" in name for name in names(sort="ibu_high")[-2:])
    assert all("Cider" in name for name in names(sort="colour_low")[-2:])


# --- one recipe --------------------------------------------------------------


def test_one_recipe(site):
    shared = library.get_recipe("backyard-pale-ale")
    assert shared.recipe.name == "Backyard Pale Ale"
    assert shared.url == BASE + "#backyard-pale-ale"
    assert shared.status == "fresh"
    assert [url for url, _ in site.requests] == [
        BASE + "index.json", BASE + "recipes/backyard-pale-ale.json",
    ]


@pytest.mark.parametrize("slug", [
    "nothing-like-it", "../index", "..%2findex", "Backyard-Pale-Ale", "a/b", "", "x" * 500,
    "backyard-pale-ale\n", "backyard-pale-ale?x=1",
])
def test_a_slug_that_is_not_in_the_index_is_never_asked_for(site, slug):
    with pytest.raises(library.SharedRecipeNotFound):
        library.get_recipe(slug)
    assert all(url == BASE + "index.json" for url, _ in site.requests)


@pytest.mark.parametrize("content", [
    b"not json", b"{}", b"x" * (70 * 1024), {"slug": "x"},
])
def test_a_broken_file_is_said_on_its_own_page(site, content):
    site.files["recipes/backyard-pale-ale.json"] = content
    with pytest.raises(library.SharedRecipeUnreadable):
        library.get_recipe("backyard-pale-ale")
    assert library.get_recipe("candle-light-tripel").recipe.name == "Candle Light Tripel"
    assert len(names()) == 5


def test_a_file_that_holds_another_recipe_is_refused(site):
    site.files["recipes/backyard-pale-ale.json"] = site.files["recipes/candle-light-tripel.json"]
    with pytest.raises(library.SharedRecipeUnreadable):
        library.get_recipe("backyard-pale-ale")


def test_the_figures_are_worked_out_here_whatever_the_file_says(site):
    site.files["recipes/backyard-pale-ale.json"]["calculated"] = {
        "og": 1.1, "fg": 1.0, "abv_percent": 13.1, "ibu": 5,
    }
    figures = library.get_recipe("backyard-pale-ale").recipe.calculated
    assert (figures.og, figures.ibu) == (1.049, 30.4)


def test_a_recipe_taken_off_the_list_is_gone(site, clock):
    library.get_recipe("backyard-pale-ale")
    site.files["index.json"]["recipes"] = [
        r for r in site.files["index.json"]["recipes"] if r["slug"] != "backyard-pale-ale"
    ]
    clock.now += library.FRESH_SECONDS + 1
    with pytest.raises(library.SharedRecipeNotFound):
        library.get_recipe("backyard-pale-ale")


def test_a_recipe_from_the_last_copy_says_so(site, clock):
    library.get_recipe("backyard-pale-ale")
    site.down = requests.ConnectionError()
    clock.now += library.FRESH_SECONDS + 1
    assert library.get_recipe("backyard-pale-ale").status == "cached"
    with pytest.raises(library.SharedRecipeUnreadable):
        library.get_recipe("candle-light-tripel")


# --- where a submission goes -------------------------------------------------


@pytest.mark.parametrize("address, form", [
    ("https://hoppybrew.github.io/recipes/",
     "https://github.com/hoppybrew/recipes/issues/new?template=share-recipe.yml"),
    ("https://hoppybrew.github.io/recipes",
     "https://github.com/hoppybrew/recipes/issues/new?template=share-recipe.yml"),
    ("https://recipes.example.org/", None),
    ("https://hoppybrew.github.io/", None),
    ("https://hoppybrew.github.io/a/b/", None),
    ("https://a.b.github.io/recipes/", None),
    ("https://github.io/recipes/", None),
    ("http://hoppybrew.github.io/recipes/", None),
])
def test_the_form_follows_from_the_address(monkeypatch, address, form):
    monkeypatch.setattr(settings, "SHARED_RECIPES_URL", address)
    assert library.new_issue_url() == form
