"""Install-specific behaviour behind settings, off or neutral by default.

Two settings from the public-release work:

- ``HOPPYBREW_HOME_ASSISTANT``: the Home Assistant REST sensors
  (``/homeassistant/*``) answer only when it is ``true``. Off, they are a 404
  and absent from the OpenAPI document, so an install that never asked for
  them does not serve them.
- ``DEVICE_INGEST_BASE_URL``: the server's root address as a device on the
  network sees it. Set, the one-time token response carries the full ingest
  URL, so the token sheet can show it even when the page was opened through a
  public hostname a device cannot use. Unset, ``ingest_url`` is null and the
  sheet falls back to the page's own address.
"""

import pytest

import config
from config import Settings

HA_PATHS = [
    "/homeassistant/summary",
    "/homeassistant/batches",
    "/homeassistant/batches/1",
    "/homeassistant/discovery/batch/1",
]


# -- Home Assistant -----------------------------------------------------------


@pytest.mark.parametrize("value", [None, "", "false", "0", "no", "off"])
def test_home_assistant_is_off_unless_asked_for(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("HOPPYBREW_HOME_ASSISTANT", raising=False)
    else:
        monkeypatch.setenv("HOPPYBREW_HOME_ASSISTANT", value)
    assert Settings().HOME_ASSISTANT_ENABLED is False


@pytest.mark.parametrize("value", ["true", "TRUE", "1", "yes", "on"])
def test_home_assistant_turns_on_with_the_env_var(monkeypatch, value):
    monkeypatch.setenv("HOPPYBREW_HOME_ASSISTANT", value)
    assert Settings().HOME_ASSISTANT_ENABLED is True


@pytest.mark.parametrize("path", HA_PATHS)
def test_home_assistant_routes_are_404_when_off(client, monkeypatch, path):
    monkeypatch.setattr(config.settings, "HOME_ASSISTANT_ENABLED", False)
    response = client.get(path)
    assert response.status_code == 404
    # The plain "not here" answer, not the batch lookup's own 404.
    assert response.json()["detail"] == "Not Found"


def test_home_assistant_routes_answer_when_on(client, monkeypatch):
    monkeypatch.setattr(config.settings, "HOME_ASSISTANT_ENABLED", True)
    assert client.get("/homeassistant/summary").status_code == 200
    assert client.get("/homeassistant/batches").status_code == 200


def test_home_assistant_routes_are_not_in_the_openapi_document_by_default():
    # The test process starts without HOPPYBREW_HOME_ASSISTANT, like a fresh
    # install, so the schema built at import leaves the routes out.
    from main import app

    paths = app.openapi()["paths"]
    assert not [p for p in paths if "homeassistant" in p]


# -- Device ingest address ----------------------------------------------------


def test_device_ingest_base_url_is_unset_by_default(monkeypatch):
    monkeypatch.delenv("DEVICE_INGEST_BASE_URL", raising=False)
    assert Settings().DEVICE_INGEST_BASE_URL is None


@pytest.mark.parametrize(
    "value, expected",
    [
        ("http://192.0.2.10:8000", "http://192.0.2.10:8000"),
        ("http://192.0.2.10:8000/", "http://192.0.2.10:8000"),
        ("  http://brew.local  ", "http://brew.local"),
        ("", None),
        ("   ", None),
    ],
)
def test_device_ingest_base_url_is_trimmed(monkeypatch, value, expected):
    monkeypatch.setenv("DEVICE_INGEST_BASE_URL", value)
    assert Settings().DEVICE_INGEST_BASE_URL == expected


def _create_device(client):
    response = client.post(
        "/devices", json={"name": "Probe", "device_type": "ispindel"}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_token_response_has_no_ingest_url_when_unset(client, monkeypatch):
    monkeypatch.setattr(config.settings, "DEVICE_INGEST_BASE_URL", None)
    created = _create_device(client)
    assert created["ingest_path"] == "/api/ingest/ispindel"
    assert created["ingest_url"] is None


def test_token_responses_carry_the_configured_ingest_url(client, monkeypatch):
    monkeypatch.setattr(
        config.settings, "DEVICE_INGEST_BASE_URL", "http://192.0.2.10:8000"
    )
    created = _create_device(client)
    assert created["ingest_url"] == "http://192.0.2.10:8000/api/ingest/ispindel"

    renewed = client.post(f"/devices/{created['id']}/token")
    assert renewed.status_code == 200, renewed.text
    assert renewed.json()["ingest_url"] == (
        "http://192.0.2.10:8000/api/ingest/ispindel"
    )
