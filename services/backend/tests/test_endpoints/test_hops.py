import pytest
import logging

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


def test_create_inventory_hop(client):
    # Create a new inventory hop
    response = client.post(
        "/inventory/hops",
        json={
            "name": "Test Hop",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Bittering",
            "form": "Pellet",
            "beta": 3.0,
            "hsi": 0.25,
            "amount": 10.0,
            "use": "Boil",
            "time": 60,
            "notes": "Test notes",
            "display_amount": "10 grams",
            "inventory": 5.0,
            "display_time": "60 minutes",
        },
    )
    assert (
        response.status_code == 201
    ), f"""
    Unexpected status code: {response.status_code}"""

    hop = response.json()
    assert hop["name"] == "Test Hop"


def test_get_all_inventory_hops(client):
    # Create a new inventory hop to ensure there's at least one entry
    client.post(
        "/inventory/hops",
        json={
            "name": "Test Hop",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Bittering",
            "form": "Pellet",
            "beta": 3.0,
            "hsi": 0.25,
            "amount": 10.0,
            "use": "Boil",
            "time": 60,
            "notes": "Test notes",
            "display_amount": "10 grams",
            "inventory": 5.0,
            "display_time": "60 minutes",
        },
    )
    # Get all inventory hops
    response = client.get("/inventory/hops")
    assert (
        response.status_code == 200
    ), f"""
    Unexpected status code: {response.status_code}"""

    hops = response.json()
    assert isinstance(hops, list)
    assert len(hops) > 0


def test_get_inventory_hop(client):
    # Create a new inventory hop
    response = client.post(
        "/inventory/hops",
        json={
            "name": "Test Hop",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Bittering",
            "form": "Pellet",
            "beta": 3.0,
            "hsi": 0.25,
            "amount": 10.0,
            "use": "Boil",
            "time": 60,
            "notes": "Test notes",
            "display_amount": "10 grams",
            "inventory": 5.0,
            "display_time": "60 minutes",
        },
    )
    hop = response.json()
    hop_id = hop["id"]

    # Fetch the created inventory hop
    response = client.get(f"/inventory/hops/{hop_id}")
    assert (
        response.status_code == 200
    ), f"""
    Unexpected status code: {response.status_code}"""

    hop = response.json()
    assert hop["name"] == "Test Hop"


def test_update_inventory_hop(client):
    # Create a new inventory hop
    response = client.post(
        "/inventory/hops",
        json={
            "name": "Test Hop",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Bittering",
            "form": "Pellet",
            "beta": 3.0,
            "hsi": 0.25,
            "amount": 10.0,
            "use": "Boil",
            "time": 60,
            "notes": "Test notes",
            "display_amount": "10 grams",
            "inventory": 5.0,
            "display_time": "60 minutes",
        },
    )
    hop = response.json()
    hop_id = hop["id"]

    # Update the created inventory hop
    response = client.put(
        f"/inventory/hops/{hop_id}",
        json={
            "name": "Updated Test Hop",
            "origin": "Germany",
            "alpha": 6.0,
            "type": "Aroma",
            "form": "Leaf",
            "beta": 3.5,
            "hsi": 0.3,
            "amount": 15.0,
            "use": "Dry Hop",
            "time": 30,
            "notes": "Updated test notes",
            "display_amount": "15 grams",
            "inventory": 10.0,
            "display_time": "30 minutes",
        },
    )
    assert (
        response.status_code == 200
    ), f"""
    Unexpected status code: {response.status_code}"""

    hop = response.json()
    assert hop["name"] == "Updated Test Hop"


def test_delete_inventory_hop(client):
    # Create a new inventory hop
    response = client.post(
        "/inventory/hops",
        json={
            "name": "Test Hop",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Bittering",
            "form": "Pellet",
            "beta": 3.0,
            "hsi": 0.25,
            "amount": 10.0,
            "use": "Boil",
            "time": 60,
            "notes": "Test notes",
            "display_amount": "10 grams",
            "inventory": 5.0,
            "display_time": "60 minutes",
        },
    )
    hop = response.json()
    hop_id = hop["id"]

    # Delete the created inventory hop
    response = client.delete(f"/inventory/hops/{hop_id}")
    assert (
        response.status_code == 204
    ), f"""
    Unexpected status code: {response.status_code}"""

    # Verify the hop was deleted
    response = client.get(f"/inventory/hops/{hop_id}")
    assert (
        response.status_code == 404
    ), f"""
    Unexpected status code: {response.status_code}"""


if __name__ == "__main__":
    pytest.main()
