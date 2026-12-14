"""
CRUD + balance tests for the inventory ledger endpoints (issue #13).

Covers api/endpoints/stock_ledger.py (mounted at /inventory): item CRUD plus
transaction-driven balance (current_stock is a signed sum of transaction
quantities — callers send negative quantities for outflows).
"""


import pytest


def _make_item(client, name="Pale Malt", category="fermentable", unit="kg"):
    resp = client.post(
        "/inventory/items",
        json={"name": name, "category": category, "default_unit": unit},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _add_txn(client, item_id, qty, txn_type, unit="kg"):
    resp = client.post(
        "/inventory/transactions",
        json={
            "stock_item_id": item_id,
            "transaction_type": txn_type,
            "quantity": qty,
            "unit": unit,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Item CRUD
# ---------------------------------------------------------------------------
def test_create_item(client):
    item = _make_item(client, name="Cascade", category="hop", unit="g")
    assert item["id"] > 0
    assert item["name"] == "Cascade"
    assert item["category"] == "hop"


def test_new_item_has_zero_balance(client):
    item = _make_item(client)
    resp = client.get(f"/inventory/items/{item['id']}")
    assert resp.status_code == 200
    assert resp.json()["current_stock"] == 0


def test_list_items_includes_created(client):
    item = _make_item(client, name="Munich")
    resp = client.get("/inventory/items")
    assert resp.status_code == 200
    assert any(i["id"] == item["id"] for i in resp.json())


def test_update_item_name(client):
    item = _make_item(client, name="OldName")
    resp = client.put(f"/inventory/items/{item['id']}", json={"name": "NewName"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "NewName"


def test_get_missing_item_is_404(client):
    assert client.get("/inventory/items/999999").status_code == 404


def test_delete_item_then_404(client):
    item = _make_item(client, name="ToDelete")
    assert client.delete(f"/inventory/items/{item['id']}").status_code == 200
    assert client.get(f"/inventory/items/{item['id']}").status_code == 404


# ---------------------------------------------------------------------------
# Transactions / balance
# ---------------------------------------------------------------------------
def test_purchase_increases_balance(client):
    item = _make_item(client, name="Balance1")
    _add_txn(client, item["id"], 10, "purchase")
    resp = client.get(f"/inventory/items/{item['id']}")
    assert resp.json()["current_stock"] == 10


def test_use_decreases_balance(client):
    item = _make_item(client, name="Balance2")
    _add_txn(client, item["id"], 10, "purchase")
    _add_txn(client, item["id"], -3, "use")
    resp = client.get(f"/inventory/items/{item['id']}")
    assert resp.json()["current_stock"] == 7


def test_transaction_on_missing_item_is_404(client):
    resp = client.post(
        "/inventory/transactions",
        json={
            "stock_item_id": 999999,
            "transaction_type": "purchase",
            "quantity": 5,
            "unit": "kg",
        },
    )
    assert resp.status_code == 404


def test_list_transactions_with_batch_link_does_not_500(client, sample_batch):
    """Regression for #320: listing transactions must not 500 once a
    batch-linked transaction exists. The serializer read `trans.batch.name`,
    but Batches defines `batch_name` (no `name`), so it raised AttributeError
    and 500'd the whole list after the first batch usage."""
    item = _make_item(client, name="Citra", category="hop", unit="g")
    resp = client.post(
        "/inventory/transactions",
        json={
            "stock_item_id": item["id"],
            "transaction_type": "use",
            "quantity": -50,
            "unit": "g",
            "batch_id": sample_batch["id"],
        },
    )
    assert resp.status_code == 200, resp.text

    listing = client.get("/inventory/transactions")
    assert listing.status_code == 200, listing.text
    batch_rows = [r for r in listing.json() if r.get("batch_id") == sample_batch["id"]]
    assert batch_rows, "expected the batch-linked transaction in the list"
    assert batch_rows[0]["batch_name"] == sample_batch["batch_name"]


def _count_queries_during(fn):
    """Count SQL statements issued while calling fn() (proves N+1 is gone)."""
    from sqlalchemy import event
    from database import engine

    stmts = []

    def before(conn, cursor, statement, params, context, executemany):
        low = statement.strip().lower()
        # Ignore the create_all(checkfirst) table-existence probing that get_db
        # runs on every request under TESTING=1 (not present in prod) so we
        # measure only the endpoint's real queries.
        if "sqlite_master" in low or low.startswith("pragma") or low.startswith("create"):
            return
        stmts.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    try:
        fn()
    finally:
        event.remove(engine, "before_cursor_execute", before)
    return len(stmts)


def test_list_items_query_count_is_constant_not_n_plus_1(client):
    """#308: GET /inventory/items must issue a constant number of queries
    regardless of item count — adding items must NOT add queries."""
    def seed(n, prefix):
        for i in range(n):
            it = _make_item(client, name=f"{prefix}{i}", category="hop", unit="g")
            _add_txn(client, it["id"], 10, "purchase", unit="g")

    def list_call():
        resp = client.get("/inventory/items")
        assert resp.status_code == 200, resp.text

    seed(5, "A")
    q_small = _count_queries_during(list_call)   # 5 items
    seed(10, "B")
    q_large = _count_queries_during(list_call)   # 15 items

    assert q_large <= q_small + 1, (
        f"query count grew with item count ({q_small} -> {q_large}) — still N+1"
    )
    assert q_small <= 8, f"unexpectedly many queries for 5 items: {q_small}"


def test_dashboard_query_count_is_constant_not_n_plus_1(client):
    """#308: /inventory/dashboard must not scale queries with item count."""
    def seed(n, prefix):
        for i in range(n):
            it = _make_item(client, name=f"{prefix}{i}", category="fermentable")
            _add_txn(client, it["id"], 5, "purchase")

    def dash_call():
        resp = client.get("/inventory/dashboard")
        assert resp.status_code == 200, resp.text

    seed(5, "D")
    q_small = _count_queries_during(dash_call)
    seed(10, "E")
    q_large = _count_queries_during(dash_call)
    assert q_large <= q_small + 1, (
        f"dashboard query count grew with item count ({q_small} -> {q_large})"
    )


# ---------------------------------------------------------------------------
# #312: the low-stock filter is applied before pagination, not after it
# ---------------------------------------------------------------------------


def _make_item_with_reorder_point(client, name, reorder_point, stock=None):
    resp = client.post(
        "/inventory/items",
        json={
            "name": name,
            "category": "hop",
            "default_unit": "g",
            "reorder_point": reorder_point,
        },
    )
    assert resp.status_code == 200, resp.text
    item = resp.json()
    if stock:
        _add_txn(client, item["id"], stock, "purchase", unit="g")
    return item


def _seed_low_stock_behind_well_stocked(client):
    """Four well-stocked items that sort first, then three low ones.

    The list is ordered by category and name, so with a small ``limit`` the
    first raw page holds only well-stocked rows -- the shape that used to come
    back empty.
    """
    for letter in "ABCD":
        _make_item_with_reorder_point(client, f"{letter} plenty", 100, stock=500)
    low = [
        # below the reorder point
        _make_item_with_reorder_point(client, "X low", 100, stock=20),
        # exactly on it: "at or below" is low, the same rule the dashboard uses
        _make_item_with_reorder_point(client, "Y on the line", 100, stock=100),
        # never purchased: a balance of nothing is 0, which is below 100
        _make_item_with_reorder_point(client, "Z never bought", 100),
    ]
    # No reorder point at all: never low, however little there is.
    _make_item_with_reorder_point(client, "ZZ untracked", None)
    return [item["id"] for item in low]


def test_low_stock_page_is_filled_from_beyond_the_first_raw_page(client):
    low_ids = _seed_low_stock_behind_well_stocked(client)

    resp = client.get("/inventory/items", params={"low_stock_only": True, "limit": 2})

    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert [item["id"] for item in page] == low_ids[:2]
    assert all(item["is_low_stock"] for item in page)


def test_every_low_stock_item_is_reachable_by_paging(client):
    low_ids = _seed_low_stock_behind_well_stocked(client)

    seen = []
    for offset in (0, 2, 4):
        resp = client.get(
            "/inventory/items",
            params={"low_stock_only": True, "limit": 2, "offset": offset},
        )
        assert resp.status_code == 200, resp.text
        seen.extend(item["id"] for item in resp.json())

    assert seen == low_ids


def test_low_stock_list_matches_the_dashboard_count(client):
    low_ids = _seed_low_stock_behind_well_stocked(client)

    listed = client.get("/inventory/items", params={"low_stock_only": True}).json()
    dashboard = client.get("/inventory/dashboard").json()

    assert len(listed) == len(low_ids) == dashboard["low_stock_count"]


def test_low_stock_filter_follows_the_balance_after_usage(client):
    """The balance is the signed sum, so using stock can make an item low."""
    item = _make_item_with_reorder_point(client, "Cascade", 100, stock=500)
    assert client.get("/inventory/items", params={"low_stock_only": True}).json() == []

    _add_txn(client, item["id"], -450, "use", unit="g")

    listed = client.get("/inventory/items", params={"low_stock_only": True}).json()
    assert [row["id"] for row in listed] == [item["id"]]
    assert listed[0]["current_stock"] == 50


def test_without_the_filter_the_list_is_unchanged(client):
    _seed_low_stock_behind_well_stocked(client)

    everything = client.get("/inventory/items").json()

    assert len(everything) == 8
    assert sum(1 for item in everything if item["is_low_stock"]) == 3


# ---------------------------------------------------------------------------
# #319: the generic transaction insert checks the sign; a wanted item says
# what it is
# ---------------------------------------------------------------------------

STOCK_IN = ["purchase", "adjust_up", "transfer_in", "gift_in"]
STOCK_OUT = ["use", "sample", "waste", "adjust_down", "transfer_out", "gift_out"]


def _post_txn(client, item_id, qty, txn_type):
    return client.post(
        "/inventory/transactions",
        json={
            "stock_item_id": item_id,
            "transaction_type": txn_type,
            "quantity": qty,
            "unit": "kg",
        },
    )


def _balance(client, item_id):
    return client.get(f"/inventory/items/{item_id}").json()["current_stock"]


@pytest.mark.parametrize("txn_type", STOCK_IN)
def test_a_stock_in_transaction_with_a_negative_quantity_is_refused(client, txn_type):
    """A 'purchase' of -5 used to be stored and take five away from the balance."""
    item = _make_item(client)

    resp = _post_txn(client, item["id"], -5, txn_type)

    assert resp.status_code == 422, resp.text
    error = resp.json()["detail"][0]
    assert error["loc"] == ["body", "quantity"]
    assert error["msg"] == (
        f"Quantity must be positive for a '{txn_type}' transaction, which adds stock."
    )
    assert _balance(client, item["id"]) == 0
    assert client.get("/inventory/transactions").json() == []


@pytest.mark.parametrize("txn_type", STOCK_OUT)
def test_a_stock_out_transaction_with_a_positive_quantity_is_refused(client, txn_type):
    item = _make_item(client)
    _add_txn(client, item["id"], 10, "purchase")

    resp = _post_txn(client, item["id"], 3, txn_type)

    assert resp.status_code == 422, resp.text
    error = resp.json()["detail"][0]
    assert error["loc"] == ["body", "quantity"]
    assert error["msg"] == (
        f"Quantity must be negative for a '{txn_type}' transaction, which removes stock."
    )
    assert _balance(client, item["id"]) == 10


@pytest.mark.parametrize("txn_type", STOCK_IN + STOCK_OUT + ["return"])
def test_a_transaction_of_nothing_is_refused(client, txn_type):
    item = _make_item(client)

    resp = _post_txn(client, item["id"], 0, txn_type)

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"][0]["loc"] == ["body", "quantity"]
    assert "cannot be 0" in resp.json()["detail"][0]["msg"]


@pytest.mark.parametrize("txn_type", STOCK_IN)
def test_a_correctly_signed_stock_in_transaction_is_stored(client, txn_type):
    item = _make_item(client)

    resp = _post_txn(client, item["id"], 4, txn_type)

    assert resp.status_code == 200, resp.text
    assert _balance(client, item["id"]) == 4


@pytest.mark.parametrize("txn_type", STOCK_OUT)
def test_a_correctly_signed_stock_out_transaction_is_stored(client, txn_type):
    item = _make_item(client)
    _add_txn(client, item["id"], 10, "purchase")

    resp = _post_txn(client, item["id"], -4, txn_type)

    assert resp.status_code == 200, resp.text
    assert _balance(client, item["id"]) == 6


@pytest.mark.parametrize("qty", [2, -2])
def test_a_return_may_carry_either_sign(client, qty):
    """Undecided on purpose: the code calls a return both stock in and stock out."""
    item = _make_item(client)
    _add_txn(client, item["id"], 10, "purchase")

    resp = _post_txn(client, item["id"], qty, "return")

    assert resp.status_code == 200, resp.text
    assert _balance(client, item["id"]) == 10 + qty


def test_the_sign_rule_covers_every_transaction_type():
    """A type added to the literal has to be given a direction, or be 'return'."""
    from typing import get_args

    from Database.Schemas.stock_ledger import (
        STOCK_IN_TYPES,
        STOCK_OUT_TYPES,
        TransactionType,
    )

    assert not STOCK_IN_TYPES & STOCK_OUT_TYPES
    assert STOCK_IN_TYPES | STOCK_OUT_TYPES | {"return"} == set(get_args(TransactionType))
    assert STOCK_IN_TYPES == set(STOCK_IN) and STOCK_OUT_TYPES == set(STOCK_OUT)


def test_a_stored_wrong_signed_transaction_is_still_listed(client, db_session):
    """The rule is about what a client sends; a row already stored stays readable."""
    from Database.Models.stock_ledger import StockTransaction

    item = _make_item(client)
    db_session.add(
        StockTransaction(
            stock_item_id=item["id"], transaction_type="purchase", quantity=-5, unit="kg"
        )
    )
    db_session.commit()

    listing = client.get("/inventory/transactions")

    assert listing.status_code == 200, listing.text
    assert listing.json()[0]["quantity"] == -5


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"quantity": 2, "priority": "high", "notes": "for the IPA"},
        {"custom_name": ""},
        {"custom_name": "   "},
        {"product_id": None, "stock_item_id": None, "custom_name": None},
    ],
)
def test_a_wanted_item_that_names_nothing_is_refused(client, body):
    resp = client.post("/inventory/wanted", json=body)

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"][0]["msg"] == (
        "Say what to buy: give the item a name, or link it to a product or a "
        "stock item."
    )
    assert client.get("/inventory/wanted").json() == []


def test_a_wanted_item_with_a_name_is_stored(client):
    resp = client.post("/inventory/wanted", json={"custom_name": "Cascade hops"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["custom_name"] == "Cascade hops"


def test_a_wanted_item_linked_to_a_stock_item_needs_no_name(client):
    item = _make_item(client, name="Citra", category="hop", unit="g")

    resp = client.post("/inventory/wanted", json={"stock_item_id": item["id"]})

    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_item_id"] == item["id"]
    assert resp.json()["custom_name"] is None


def test_a_stored_wanted_item_that_names_nothing_is_still_listed(client, db_session):
    from Database.Models.stock_ledger import WantedItem

    db_session.add(WantedItem(quantity=1))
    db_session.commit()

    listing = client.get("/inventory/wanted")

    assert listing.status_code == 200, listing.text
    assert len(listing.json()) == 1


# The same rule on PUT. POST refuses a row that names nothing; an update could
# still empty an existing one, by clearing the name, the product and the stock
# item in one body. The rule is applied to the row as the update would leave it.

WHAT_TO_BUY = (
    "Say what to buy: give the item a name, or link it to a product or a "
    "stock item."
)


@pytest.mark.parametrize(
    "body",
    [
        {"product_id": None, "stock_item_id": None, "custom_name": None},
        {"custom_name": None},
        {"custom_name": ""},
        {"custom_name": "   "},
    ],
)
def test_an_update_cannot_leave_a_wanted_item_naming_nothing(client, body):
    created = client.post("/inventory/wanted", json={"custom_name": "Cascade hops"})
    item_id = created.json()["id"]

    resp = client.put(f"/inventory/wanted/{item_id}", json={"quantity": 3, **body})

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == WHAT_TO_BUY
    # Nothing of the refused update was stored, the quantity included.
    stored = client.get("/inventory/wanted").json()[0]
    assert stored["custom_name"] == "Cascade hops"
    assert stored["quantity"] == 1


def test_an_update_cannot_unlink_the_only_thing_a_wanted_item_names(client):
    item = _make_item(client, name="Citra", category="hop", unit="g")
    created = client.post("/inventory/wanted", json={"stock_item_id": item["id"]})
    item_id = created.json()["id"]

    resp = client.put(f"/inventory/wanted/{item_id}", json={"stock_item_id": None})

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == WHAT_TO_BUY
    assert client.get("/inventory/wanted").json()[0]["stock_item_id"] == item["id"]


def test_an_update_may_swap_one_way_of_naming_a_wanted_item_for_another(client):
    item = _make_item(client, name="Citra", category="hop", unit="g")
    created = client.post("/inventory/wanted", json={"custom_name": "Citra"})
    item_id = created.json()["id"]

    linked = client.put(
        f"/inventory/wanted/{item_id}",
        json={"stock_item_id": item["id"], "custom_name": None},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["stock_item_id"] == item["id"]
    assert linked.json()["custom_name"] is None

    renamed = client.put(
        f"/inventory/wanted/{item_id}",
        json={"stock_item_id": None, "custom_name": "Citra 2026 crop"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["stock_item_id"] is None
    assert renamed.json()["custom_name"] == "Citra 2026 crop"


def test_an_update_that_does_not_touch_the_name_is_unaffected(client):
    """What the shopping-list and order pages send: never the three fields."""
    created = client.post("/inventory/wanted", json={"custom_name": "Cascade hops"})
    item_id = created.json()["id"]

    resp = client.put(
        f"/inventory/wanted/{item_id}", json={"quantity": 4, "priority": "high"}
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["quantity"] == 4
    assert resp.json()["custom_name"] == "Cascade hops"


def test_a_stored_wanted_item_that_names_nothing_can_still_be_updated(
    client, db_session
):
    """An older row that is already empty is not locked by the rule.

    Changing its quantity or status is not what empties it, so that still
    works; giving it a name is the repair and works too. Only an update that
    touches the three fields and leaves all of them empty is refused.
    """
    from Database.Models.stock_ledger import WantedItem

    row = WantedItem(quantity=1)
    db_session.add(row)
    db_session.commit()
    path = f"/inventory/wanted/{row.id}"

    assert client.put(path, json={"quantity": 2}).status_code == 200
    assert client.put(path, json={"custom_name": ""}).status_code == 422
    named = client.put(path, json={"custom_name": "Found it"})
    assert named.status_code == 200, named.text
    assert named.json()["custom_name"] == "Found it"


# ---------------------------------------------------------------------------
# #561: an order is received once, and its steps only move forward
# ---------------------------------------------------------------------------
def test_a_second_receive_is_a_409_and_the_stock_is_not_doubled(client):
    wanted = client.post(
        "/inventory/wanted",
        json={"custom_name": "Gypsum", "category": "misc", "quantity": 1},
    ).json()
    body = {"received_quantity": 500, "unit": "g", "unit_cost": 0.01}

    first = client.post(f"/inventory/wanted/{wanted['id']}/receive", json=body)
    assert first.status_code == 200, first.text
    again = client.post(f"/inventory/wanted/{wanted['id']}/receive", json=body)

    assert again.status_code == 409
    assert "already received" in again.json()["detail"]
    item = client.get(f"/inventory/items/{first.json()['stock_item_id']}").json()
    assert item["current_stock"] == 500

    shipped = client.post(
        f"/inventory/wanted/{wanted['id']}/ship", json={"tracking_number": "T"}
    )
    assert shipped.status_code == 409
