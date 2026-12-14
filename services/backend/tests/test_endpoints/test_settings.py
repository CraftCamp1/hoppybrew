"""Tests for the global app settings (singleton) endpoint (#65)."""


def test_settings_empty_by_default(client):
    response = client.get("/settings")
    assert response.status_code == 200
    assert response.json() == {}


def test_settings_put_then_get_roundtrip(client):
    prefs = {"unitSystem": "metric", "currency": "NOK", "gravityUnit": "plato"}
    put = client.put("/settings", json=prefs)
    assert put.status_code == 200
    assert put.json() == prefs

    got = client.get("/settings")
    assert got.status_code == 200
    assert got.json() == prefs


def test_settings_is_singleton_latest_write_wins(client):
    client.put("/settings", json={"currency": "EUR"})
    client.put("/settings", json={"currency": "USD"})
    assert client.get("/settings").json() == {"currency": "USD"}
