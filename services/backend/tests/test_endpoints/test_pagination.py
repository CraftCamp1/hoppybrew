"""Tests for additive list-endpoint pagination (issue #10)."""

import pytest


def _make_hop(client, name):
    resp = client.post(
        "/inventory/hops",
        json={"name": name, "origin": "USA", "alpha": 5.5, "form": "Pellet"},
    )
    assert resp.status_code == 201, resp.text


@pytest.fixture()
def five_hops(client):
    for i in range(5):
        _make_hop(client, f"Hop {i}")


def test_no_params_returns_all_with_total_header(client, five_hops):
    resp = client.get("/inventory/hops")
    assert resp.status_code == 200
    body = resp.json()
    # Backward compatible: still a bare array, all records returned.
    assert isinstance(body, list)
    assert len(body) == 5
    assert resp.headers["X-Total-Count"] == "5"


def test_limit_slices_results_but_total_is_full_count(client, five_hops):
    resp = client.get("/inventory/hops", params={"limit": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert resp.headers["X-Total-Count"] == "5"


def test_skip_and_limit_paging(client, five_hops):
    page1 = client.get("/inventory/hops", params={"skip": 0, "limit": 2}).json()
    page2 = client.get("/inventory/hops", params={"skip": 2, "limit": 2}).json()
    page3 = client.get("/inventory/hops", params={"skip": 4, "limit": 2}).json()
    assert len(page1) == 2 and len(page2) == 2 and len(page3) == 1
    ids = {h["id"] for h in page1 + page2 + page3}
    assert len(ids) == 5  # no overlap, full coverage


def test_skip_beyond_end_returns_empty(client, five_hops):
    resp = client.get("/inventory/hops", params={"skip": 99, "limit": 10})
    assert resp.status_code == 200
    assert resp.json() == []
    assert resp.headers["X-Total-Count"] == "5"


def test_limit_over_max_is_rejected(client):
    resp = client.get("/inventory/hops", params={"limit": 101})
    assert resp.status_code == 422


def test_negative_skip_is_rejected(client):
    resp = client.get("/inventory/hops", params={"skip": -1})
    assert resp.status_code == 422


def test_recipes_endpoint_accepts_pagination(client):
    resp = client.get("/recipes", params={"limit": 10})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    assert "X-Total-Count" in resp.headers


def test_batches_endpoint_accepts_pagination(client):
    resp = client.get("/batches", params={"limit": 10})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    assert "X-Total-Count" in resp.headers
