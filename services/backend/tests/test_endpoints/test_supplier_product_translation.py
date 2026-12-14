"""LibreTranslate is optional (#377).

Compose used to run a LibreTranslate container next to the app purely so
scraped supplier descriptions could be translated. It was never deployed, and
dropping it from compose is only safe if the code treats it as optional - these
tests pin that: no URL means no translation attempt, and a configured URL that
does not answer must not break a product refresh.
"""

from unittest.mock import patch

import pytest
import requests

from api.endpoints import supplier_products as sp
from config import settings


@pytest.fixture()
def no_libretranslate(monkeypatch):
    monkeypatch.setattr(settings, "LIBRETRANSLATE_URL", None)


def test_no_url_means_no_translation(no_libretranslate):
    """The refresh endpoint only translates when this returns a base URL."""
    assert sp._libretranslate_base_url() is None


def test_a_blank_url_is_also_off(monkeypatch):
    """An empty value in .env must read as "off", not as a relative URL."""
    monkeypatch.setattr(settings, "LIBRETRANSLATE_URL", "   ")
    assert sp._libretranslate_base_url() is None


def test_a_configured_url_loses_its_trailing_slash(monkeypatch):
    monkeypatch.setattr(settings, "LIBRETRANSLATE_URL", "http://libretranslate:5000/")
    assert sp._libretranslate_base_url() == "http://libretranslate:5000"


def test_an_unreachable_service_degrades_quietly():
    """A stale LIBRETRANSLATE_URL must not turn a refresh into a 500."""
    with patch.object(sp.requests, "post", side_effect=requests.ConnectionError("gone")):
        assert sp._libretranslate_detect("Popis produktu", "http://libretranslate:5000") is None
        assert (
            sp._libretranslate_translate(
                "Popis produktu",
                base_url="http://libretranslate:5000",
                target_lang="en",
            )
            is None
        )
