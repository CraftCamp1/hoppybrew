"""The things called ``owner`` or ``created_by``, and what each one is (#446).

#446 found four. Two were dead and are gone; what is left is an account
(``owner_id``, on six tables) and one free-text label:

====================================  ==========  ===============================
column                                type        what it is
====================================  ==========  ===============================
``recipes.owner_id``                  FK -> user  the account the recipe belongs to
``batches.owner_id``                  FK -> user  the account that brewed the batch
``<profile>.owner_id`` (four, #447)   FK -> user  the account that set the profile up
``stock_transactions.created_by``     text        who or what wrote the row: a
                                                  process, or a stock count's
                                                  username
``inventory_transactions.created_by`` text        **dropped** in ``0088``
``beer_styles.created_by``            integer     **dropped** in ``0081``
====================================  ==========  ===============================

``stock_transactions.created_by`` was not renamed (``source`` was the
suggestion): it holds usernames as well as process names, and the open ledger
work reads it by that name. So what keeps the next "like the owner column"
feature from joining it to ``user.id`` is the note at its definition and the
shapes pinned here. If one of these fails because a ``created_by`` really has
become an account, it should have become an ``owner_id``.
"""

from sqlalchemy import Integer, String

import Database.Models as models
import Database.Schemas as schemas
from database import Base
from Database.Models.stock_ledger import StockTransaction
from Database.Schemas.stock_ledger import StockTransactionResponse
from modules.ownership import OWNED_TABLES
from tests.test_endpoints.test_inventory_management import (
    create_batch_with_inventory,
)


def _foreign_keys(column):
    return {fk.target_fullname for fk in column.foreign_keys}


# ---------------------------------------------------------------------------
# the dead ones
# ---------------------------------------------------------------------------


def test_beer_styles_no_longer_has_a_created_by():
    assert "created_by" not in models.BeerStyle.__table__.columns
    assert "created_by" not in schemas.BeerStyle.model_fields


def test_a_beer_style_is_served_without_the_key(client):
    created = client.post("/beer-styles", json={"name": "House Bitter"})
    assert created.status_code in (200, 201), created.text
    assert "created_by" not in created.json()

    listed = client.get("/beer-styles")
    assert listed.status_code == 200, listed.text
    assert listed.json()
    assert all("created_by" not in style for style in listed.json())


def test_inventory_transactions_no_longer_has_a_created_by():
    assert "created_by" not in models.InventoryTransaction.__table__.columns
    assert "created_by" not in schemas.InventoryTransaction.model_fields


def test_ingredient_tracking_serves_its_transactions_without_the_key(
    client, db_session
):
    """The one response that carried ``inventory_transactions.created_by``,
    always as ``null``."""
    batch_id, hops, _ = create_batch_with_inventory(client, db_session)
    consumed = client.post(
        f"/batches/{batch_id}/consume-ingredients",
        json={
            "ingredients": [
                {
                    "inventory_item_id": hops[0].id,
                    "inventory_item_type": "hop",
                    "quantity_used": 0.5,
                    "unit": "kg",
                }
            ]
        },
    )
    assert consumed.status_code == 200, consumed.text

    response = client.get(f"/batches/{batch_id}/ingredient-tracking")
    assert response.status_code == 200, response.text
    [transaction] = response.json()["transactions"]
    assert transaction["quantity_change"] == -0.5
    assert "created_by" not in transaction


def test_only_one_column_is_still_called_created_by():
    """A new ``created_by`` anywhere is a fifth meaning of the word: if it is
    an account it is an ``owner_id``, otherwise name it for what it holds."""
    named = sorted(
        "%s.%s" % (table.name, column.name)
        for table in Base.metadata.tables.values()
        for column in table.columns
        if column.name == "created_by"
    )
    assert named == ["stock_transactions.created_by"]


def test_no_other_table_has_an_integer_called_created_by():
    """The trap #446 describes: an integer named like a user reference.

    A new ``created_by`` that is an INTEGER is either a foreign key that
    should be called ``owner_id``, or the same mistake again.
    """
    offenders = [
        "%s.%s" % (table.name, column.name)
        for table in Base.metadata.tables.values()
        for column in table.columns
        if column.name == "created_by" and isinstance(column.type, Integer)
    ]
    assert offenders == []


# ---------------------------------------------------------------------------
# the living ones
# ---------------------------------------------------------------------------


def test_an_owner_is_an_account():
    # Recipes and batches (#444), and the four profile tables (#447).
    for model in (table.model for table in OWNED_TABLES):
        column = model.__table__.columns["owner_id"]
        assert isinstance(column.type, Integer)
        assert _foreign_keys(column) == {"user.id"}, model.__tablename__


def test_the_ledger_created_by_is_free_text_and_not_an_account():
    column = StockTransaction.__table__.columns["created_by"]
    assert isinstance(column.type, String)
    assert _foreign_keys(column) == set()
    assert column.nullable is True


def test_the_ledger_one_is_served_and_the_api_cannot_set_it(client):
    """A row entered through these routes has no label; the importer and a
    stock count write one (``test_stock_count`` pins the username). It is in
    the response so a ledger line can be explained."""
    assert "created_by" in StockTransactionResponse.model_fields
    item = client.post(
        "/inventory/items",
        json={"name": "Pale Malt", "category": "fermentable", "default_unit": "kg"},
    ).json()

    body = {
        "stock_item_id": item["id"],
        "quantity": 1,
        "unit": "kg",
        "unit_cost": "2.50",
    }
    # Since #430 the key is refused by name rather than dropped.
    refused = client.post(
        "/inventory/transactions/purchase", json={**body, "created_by": "somebody"}
    )
    assert refused.status_code == 422
    assert [e["loc"] for e in refused.json()["detail"]] == [["body", "created_by"]]

    response = client.post("/inventory/transactions/purchase", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["created_by"] is None
