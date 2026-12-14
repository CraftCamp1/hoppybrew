"""Endpoint tests for the batch_tasks router.

Covers CRUD, reorder, 404s and a 422, plus the subtask (parent_id) path that
regressed in #100 when the batch_tasks table was missing its parent_id column
(the frontend "Seed Defaults" action creates tasks/subtasks through POST).
"""


def test_list_tasks_unknown_batch_returns_404(client):
    response = client.get("/batches/999/tasks")
    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_list_tasks_empty_for_new_batch(client, sample_batch):
    response = client.get(f"/batches/{sample_batch['id']}/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_list_all_tasks_bulk_endpoint(client, sample_batch):
    """GET /batch-tasks returns every batch's tasks grouped by id in ONE call.

    This replaces the calendar page's per-batch request fan-out (one
    GET /batches/{id}/tasks per batch fired concurrently), which flooded the
    DB connection pool and deadlocked the backend.
    """
    batch_id = sample_batch["id"]
    client.post(f"/batches/{batch_id}/tasks", json={"title": "A", "sort_order": 1})
    client.post(f"/batches/{batch_id}/tasks", json={"title": "B", "sort_order": 0})

    response = client.get("/batch-tasks")
    assert response.status_code == 200, response.text

    grouped = response.json()
    # JSON object keys are strings even though the model keys on int batch_id.
    assert str(batch_id) in grouped
    titles = [t["title"] for t in grouped[str(batch_id)]]
    # Ordered by sort_order then id.
    assert titles == ["B", "A"]


def test_create_task_happy_path(client, sample_batch):
    batch_id = sample_batch["id"]
    payload = {
        "title": "Brew day",
        "is_milestone": True,
        "milestone_type": "brew_day",
        "scheduled_date": "2026-01-01",
        "duration_days": 1,
        "sort_order": 0,
    }
    response = client.post(f"/batches/{batch_id}/tasks", json=payload)
    assert response.status_code == 201, response.text

    task = response.json()
    assert task["title"] == "Brew day"
    assert task["is_milestone"] is True
    assert task["milestone_type"] == "brew_day"
    assert task["batch_id"] == batch_id
    assert task["parent_id"] is None


def test_create_task_unknown_batch_returns_404(client):
    response = client.post("/batches/999/tasks", json={"title": "x"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_create_task_invalid_payload_returns_422(client, sample_batch):
    # "title" is required.
    response = client.post(
        f"/batches/{sample_batch['id']}/tasks", json={"is_milestone": True}
    )
    assert response.status_code == 422


def test_create_subtask_with_parent_id(client, sample_batch):
    """Regression guard for #100: creating a subtask exercises parent_id."""
    batch_id = sample_batch["id"]
    parent = client.post(
        f"/batches/{batch_id}/tasks", json={"title": "Parent"}
    ).json()

    response = client.post(
        f"/batches/{batch_id}/tasks",
        json={"title": "Child", "parent_id": parent["id"]},
    )
    assert response.status_code == 201, response.text
    assert response.json()["parent_id"] == parent["id"]


def test_seed_defaults_creates_multiple_tasks(client, sample_batch):
    """Emulates the frontend "Seed Defaults" action: several POSTs in a row."""
    batch_id = sample_batch["id"]
    defaults = ["Brew day", "Dry hop", "Cold crash", "Keg day", "Ready"]
    for idx, title in enumerate(defaults):
        resp = client.post(
            f"/batches/{batch_id}/tasks",
            json={"title": title, "sort_order": idx},
        )
        assert resp.status_code == 201, resp.text

    listing = client.get(f"/batches/{batch_id}/tasks")
    assert listing.status_code == 200
    titles = [t["title"] for t in listing.json()]
    assert titles == defaults  # returned in sort_order


def test_update_task(client, sample_batch):
    batch_id = sample_batch["id"]
    task = client.post(
        f"/batches/{batch_id}/tasks", json={"title": "Old"}
    ).json()

    response = client.patch(
        f"/batches/{batch_id}/tasks/{task['id']}",
        json={"title": "New", "notes": "updated"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "New"
    assert body["notes"] == "updated"


def test_update_task_unknown_returns_404(client, sample_batch):
    response = client.patch(
        f"/batches/{sample_batch['id']}/tasks/999", json={"title": "x"}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found"


def test_delete_task(client, sample_batch):
    batch_id = sample_batch["id"]
    task = client.post(
        f"/batches/{batch_id}/tasks", json={"title": "Delete me"}
    ).json()

    response = client.delete(f"/batches/{batch_id}/tasks/{task['id']}")
    assert response.status_code == 204

    listing = client.get(f"/batches/{batch_id}/tasks").json()
    assert listing == []


def test_delete_task_unknown_returns_404(client, sample_batch):
    response = client.delete(f"/batches/{sample_batch['id']}/tasks/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found"


def test_reorder_tasks(client, sample_batch):
    batch_id = sample_batch["id"]
    a = client.post(f"/batches/{batch_id}/tasks", json={"title": "A", "sort_order": 0}).json()
    b = client.post(f"/batches/{batch_id}/tasks", json={"title": "B", "sort_order": 1}).json()

    response = client.put(
        f"/batches/{batch_id}/tasks/reorder",
        json={"ordered_ids": [b["id"], a["id"]]},
    )
    assert response.status_code == 200, response.text
    ordered = [t["title"] for t in response.json()]
    assert ordered == ["B", "A"]
