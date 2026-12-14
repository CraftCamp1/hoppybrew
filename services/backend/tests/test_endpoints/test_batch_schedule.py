"""Endpoint tests for the batch_schedule router.

Covers GET/PUT of per-batch step schedules: happy path, upsert + prune on
re-save, 404 on unknown batch, and 422 on an invalid payload.
"""


def test_get_schedule_unknown_batch_returns_404(client):
    response = client.get("/batches/999/schedule")
    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_get_schedule_empty_for_new_batch(client, sample_batch):
    response = client.get(f"/batches/{sample_batch['id']}/schedule")
    assert response.status_code == 200
    assert response.json() == []


def test_put_schedule_creates_items(client, sample_batch):
    batch_id = sample_batch["id"]
    payload = [
        {"step": "brew", "scheduled_date": "2026-01-01", "notes": "brew day"},
        {"step": "ferment", "scheduled_date": "2026-01-02"},
    ]
    response = client.put(f"/batches/{batch_id}/schedule", json=payload)
    assert response.status_code == 200, response.text

    items = response.json()
    assert {i["step"] for i in items} == {"brew", "ferment"}
    brew = next(i for i in items if i["step"] == "brew")
    assert brew["scheduled_date"] == "2026-01-01"
    assert brew["notes"] == "brew day"


def test_put_schedule_upserts_and_prunes(client, sample_batch):
    batch_id = sample_batch["id"]
    client.put(
        f"/batches/{batch_id}/schedule",
        json=[
            {"step": "brew", "scheduled_date": "2026-01-01"},
            {"step": "ferment", "scheduled_date": "2026-01-02"},
        ],
    )

    # Re-save: update "brew", drop "ferment", add "package".
    response = client.put(
        f"/batches/{batch_id}/schedule",
        json=[
            {"step": "brew", "completed_date": "2026-01-03"},
            {"step": "package", "scheduled_date": "2026-01-10"},
        ],
    )
    assert response.status_code == 200, response.text

    items = {i["step"]: i for i in response.json()}
    assert set(items) == {"brew", "package"}
    assert items["brew"]["completed_date"] == "2026-01-03"
    assert items["brew"]["scheduled_date"] is None  # overwritten by upsert

    # Persistence check via GET.
    fetched = client.get(f"/batches/{batch_id}/schedule").json()
    assert {i["step"] for i in fetched} == {"brew", "package"}


def test_put_schedule_unknown_batch_returns_404(client):
    response = client.put("/batches/999/schedule", json=[{"step": "brew"}])
    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_put_schedule_invalid_payload_returns_422(client, sample_batch):
    # "step" is required on each schedule item.
    response = client.put(
        f"/batches/{sample_batch['id']}/schedule", json=[{"notes": "no step"}]
    )
    assert response.status_code == 422
