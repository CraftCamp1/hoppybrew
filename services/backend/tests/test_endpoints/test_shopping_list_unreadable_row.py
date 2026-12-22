"""One row the app does not know the words of must not take the list down.

``wanted_items.priority``, ``category`` and ``status`` are plain VARCHARs. A
row written outside the API with a priority of "medium" made ``GET
/inventory/wanted`` answer 500, and the shopping list and the Orders page with
it.
"""

import pytest
from Database.Models.stock_ledger import WantedItem


def _row(db, **values):
    row = WantedItem(custom_name="Gypsum", quantity=1, **values)
    db.add(row)
    db.commit()
    return row.id


@pytest.mark.parametrize(
    "column, stored, shown",
    [
        ("priority", "medium", "normal"),
        ("category", "gadget", "other"),
        ("status", "lost", "wanted"),
    ],
)
def test_an_unknown_word_reads_as_the_default(client, db_session, column, stored, shown):
    values = {"priority": "high", "category": "misc", "status": "wanted", column: stored}
    bad = _row(db_session, **values)

    one = client.get(f"/inventory/wanted/{bad}")
    assert one.status_code == 200, one.text
    assert one.json()[column] == shown
    # Reading does not rewrite the row.
    db_session.expire_all()
    assert getattr(db_session.get(WantedItem, bad), column) == stored


def test_a_bad_row_leaves_the_rest_of_the_list_readable(client, db_session):
    good = _row(db_session, priority="urgent", category="hop", status="wanted")
    bad = _row(db_session, priority="medium", category="misc", status="wanted")
    empty = _row(db_session, category="misc", status="received")
    # The column default fills a missing priority in, so clear it afterwards.
    db_session.get(WantedItem, empty).priority = None
    db_session.commit()

    listed = client.get("/inventory/wanted")
    assert listed.status_code == 200, listed.text
    assert {r["id"]: r["priority"] for r in listed.json()} == {good: "urgent", bad: "normal"}

    received = client.get("/inventory/wanted", params={"status": "received"})
    assert received.status_code == 200, received.text
    assert [r["priority"] for r in received.json()] == ["normal"]


def test_a_null_priority_in_an_update_is_no_change(client, db_session):
    row = _row(db_session, priority="high", category="misc", status="wanted")
    resp = client.put(f"/inventory/wanted/{row}", json={"priority": None, "quantity": 3})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["priority"], resp.json()["quantity"]) == ("high", 3)


def test_writing_an_unknown_priority_is_still_refused(client):
    body = {"custom_name": "Gypsum", "priority": "medium"}
    assert client.post("/inventory/wanted", json=body).status_code == 422
