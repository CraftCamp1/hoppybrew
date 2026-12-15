"""The catalogue by our own categories and tags (#711).

``GET /supplier-products`` and ``/grouped`` filter by ``group`` (our top
category), ``subcategory`` and ``tag`` (repeatable, all must match);
``/stats`` answers our tree with counts for the shop-like filter; the
grouped view can keep its groups in the tree's order (``sections``); every
product says its category, subcategory and tags. A product created or edited
through the API is classified too.
"""

import Database.Models.Suppliers as models
from modules.product_taxonomy_service import apply_taxonomy


def _supplier(db, name="Example Homebrew Shop"):
    supplier = models.ScrapingSupplier(name=name, website_url="https://shop.example", country_code="SK")
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier, name, category="equipment", path=None, **fields):
    row = models.SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{abs(hash(name))}",
        name=name,
        category=category,
        product_data={"shop_category_path": path} if path else {},
        **fields,
    )
    apply_taxonomy(row)
    db.add(row)
    db.commit()
    return row


def _catalogue(db):
    shop = _supplier(db)
    fermenter_acc = "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob"
    return {
        "gasket15": _product(db, shop, "Tesnenie silikónové Tri Clamp 50,5mm (1,5″)", path=fermenter_acc),
        "clamp15": _product(db, shop, "Nerezová objímka Tri-CLAMP 50,5mm (1,5″)", path=fermenter_acc),
        "clamp2": _product(db, shop, "Nerezová objímka Tri-Clamp 64mm (2″)", path=fermenter_acc),
        "coupler": _product(db, shop, "NARÁŽAČ BALL LOCK NC 7/16 – PLYN NEREZ",
                            path="Narážače > Narážače na kyvety"),
        "citra50": _product(db, shop, "Citra pelety 50G", category="hop", path="Varenie piva > Chmeľ",
                            package_size="50", package_unit="g", price=3),
        "citra100": _product(db, shop, "Citra pelety 100G", category="hop", path="Varenie piva > Chmeľ",
                             package_size="100", package_unit="g", price=5),
    }


def _names(response):
    assert response.status_code == 200, response.text
    return sorted(p["name"] for p in response.json()["products"])


def test_list_filters_by_group_subcategory_and_tags(client, db_session):
    rows = _catalogue(db_session)
    assert _names(client.get("/supplier-products", params={"group": "fittings"})) == sorted(
        [rows["clamp15"].name, rows["clamp2"].name])
    assert _names(client.get("/supplier-products", params={"subcategory": "seals"})) == [rows["gasket15"].name]
    assert _names(client.get("/supplier-products", params={"tag": "tc-1.5"})) == sorted(
        [rows["gasket15"].name, rows["clamp15"].name])
    # Several tags: all of them.
    both = client.get("/supplier-products", params=[("tag", "tc-1.5"), ("tag", "silicone")])
    assert _names(both) == [rows["gasket15"].name]
    assert client.get("/supplier-products", params={"tag": "tc-1.5", "group": "fittings"}).json()["total"] == 1


def test_each_product_says_its_category_and_tags(client, db_session):
    rows = _catalogue(db_session)
    body = client.get(f"/supplier-products/{rows['coupler'].id}").json()
    assert body["taxonomy_category"] == "kegging"
    assert body["taxonomy_subcategory"] == "couplers"
    assert body["tags"] == ["ball-lock", "gas-side", "mfl", "stainless"]
    listed = client.get("/supplier-products", params={"subcategory": "couplers"}).json()["products"]
    assert listed[0]["tags"] == ["ball-lock", "gas-side", "mfl", "stainless"]


def test_section_sort_follows_the_tree(client, db_session):
    _catalogue(db_session)
    body = client.get("/supplier-products", params={"sort_by": "section"}).json()
    subs = [p["taxonomy_subcategory"] for p in body["products"]]
    assert subs == ["hops", "hops", "couplers", "tri-clamp", "tri-clamp", "seals"]


def test_stats_answer_the_tree_with_counts(client, db_session):
    _catalogue(db_session)
    tree = client.get("/supplier-products/stats").json()["taxonomy"]
    by_key = {c["key"]: c for c in tree["categories"]}
    assert [c["key"] for c in tree["categories"]] == ["ingredients", "kegging", "fittings", "seals-parts"]
    assert by_key["fittings"]["count"] == 2
    assert by_key["ingredients"]["subcategories"] == [{"key": "hops", "label": "Hops", "count": 2}]
    tags = {t["key"]: t["count"] for t in tree["tags"]}
    assert tags["tc-1.5"] == 2 and tags["ball-lock"] == 1

    # A chosen category keeps its siblings in the tree but narrows the tags.
    narrowed = client.get("/supplier-products/stats", params={"group": "fittings"}).json()["taxonomy"]
    assert len(narrowed["categories"]) == 4
    assert {t["key"] for t in narrowed["tags"]} == {"stainless", "tc-1.5", "tc-2", "tri-clamp"}
    # A chosen tag narrows the tree.
    tagged = client.get("/supplier-products/stats", params={"tag": "tc-1.5"}).json()["taxonomy"]
    assert [c["key"] for c in tagged["categories"]] == ["fittings", "seals-parts"]
    # So do the list's other filters: the search, the type and the match status.
    hops_only = client.get("/supplier-products/stats", params={"category": "hop"}).json()["taxonomy"]
    assert [c["key"] for c in hops_only["categories"]] == ["ingredients"]
    searched = client.get("/supplier-products/stats", params={"search": "citra"}).json()["taxonomy"]
    assert [c["count"] for c in searched["categories"]] == [2]
    matched = client.get("/supplier-products/stats", params={"match_status": "matched"}).json()
    assert matched["taxonomy"]["categories"] == []
    # The cards still count the whole catalogue.
    assert matched["total"] == 6


def test_grouped_view_in_sections_with_tags(client, db_session):
    _catalogue(db_session)
    body = client.get("/supplier-products/grouped", params={"sections": "true", "sort_by": "name"}).json()
    groups = body["products"]
    assert [g["taxonomy_subcategory"] for g in groups] == ["hops", "couplers", "tri-clamp", "tri-clamp", "seals"]
    hops = groups[0]
    assert hops["variant_count"] == 2 and hops["taxonomy_category"] == "ingredients"
    assert groups[1]["tags"] == ["ball-lock", "gas-side", "mfl", "stainless"]
    filtered = client.get("/supplier-products/grouped", params={"tag": "tc-2"}).json()
    assert [g["name"] for g in filtered["products"]] == ["Nerezová objímka Tri-Clamp 64mm (2″)"]


def test_a_product_made_or_edited_through_the_api_is_classified(client, db_session):
    shop = _supplier(db_session)
    created = client.post("/supplier-products", json={
        "supplier_id": shop.id, "name": "Nerezová objímka Tri-Clamp 64mm (2″)",
        "product_url": "https://shop.example/clamp", "category": "equipment",
    })
    assert created.status_code == 200, created.text
    assert created.json()["taxonomy_subcategory"] == "tri-clamp"
    assert "tc-2" in created.json()["tags"]
    edited = client.put(f"/supplier-products/{created.json()['id']}", json={"name": "Chemipro OXI 1000G"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["taxonomy_subcategory"] == "cleaners-sanitisers"
    assert edited.json()["tags"] == []


def test_unknown_filters_find_nothing_rather_than_fail(client, db_session):
    _catalogue(db_session)
    response = client.get("/supplier-products", params={"group": "nonsense", "tag": "nope"})
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_stats_tree_total_counts_every_listed_product(client, db_session):
    """#787: "All products" is the tree's ``total``, every product the list
    shows under the same filters, also those without a subcategory (the
    tree's own counts leave them out)."""
    rows = _catalogue(db_session)
    unclassified = models.SupplierProduct(
        supplier_id=rows["coupler"].supplier_id, product_url="https://shop.example/unclassified",
        name="Citra mystery box", category="hop",
    )
    db_session.add(unclassified)
    db_session.commit()

    def counted(**params):
        tree = client.get("/supplier-products/stats", params=params).json()["taxonomy"]
        listed = client.get("/supplier-products", params=params).json()["total"]
        return tree["total"], listed, sum(c["count"] for c in tree["categories"])

    assert counted() == (7, 7, 6)
    assert counted(search="citra") == (3, 3, 2)
    assert counted(tag="tc-1.5") == (2, 2, 2)
    assert counted(match_status="matched") == (0, 0, 0)
    # The chosen category does not narrow it: "All products" stays offered.
    tree = client.get("/supplier-products/stats", params={"group": "fittings"}).json()["taxonomy"]
    assert tree["total"] == 7
