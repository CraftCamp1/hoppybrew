"""Group duplicate package-size products into size variants (#134)."""

from types import SimpleNamespace

from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from modules.product_variants import group_products_into_variants, normalize_base_name


def _p(name, size, value, price, supplier_id=1, category="fermentable", pid=0):
    return SimpleNamespace(
        id=pid,
        name=name,
        package_size=size,
        package_unit="kg",
        package_size_value=value,
        price=price,
        price_per_unit=None,
        in_stock=True,
        product_url=f"http://x/{pid}",
        supplier_id=supplier_id,
        category=category,
        manufacturer="Weyermann",
        image_url=None,
    )


def test_normalize_base_name_strips_size_tokens():
    assert normalize_base_name("Pilsner Malt 1 kg", "1 kg") == "pilsner malt"
    assert normalize_base_name("Pilsner Malt 500g", "500g") == "pilsner malt"
    assert normalize_base_name("Cascade Hops 100 g") == "cascade hops"
    # No size token -> unchanged (lowercased).
    assert normalize_base_name("Irish Moss") == "irish moss"


def test_normalize_base_name_with_the_scrapers_bare_package_size():
    # The scrapers store package_size as the bare number: "1" for a 1KG row,
    # "500" for a 500G row. Replacing that text anywhere left "kg"/"g" behind
    # and cut "2021" to "202", so one malt's sizes never grouped (#39).
    assert normalize_base_name("BEST SLAD PŠENIČNÝ 1KG", "1") == "best slad pšeničný"
    assert normalize_base_name("BEST SLAD PŠENIČNÝ 500G", "500") == "best slad pšeničný"
    assert normalize_base_name("Styrian Wolf 2021- 100G", "100") == "styrian wolf 2021"
    assert normalize_base_name("Styrian Wolf 2021- 50G") == "styrian wolf 2021"
    # A package_size still in the name as a word of its own is removed.
    assert normalize_base_name("Malt Bag 1", "1") == "malt bag"


def test_grouping_collapses_sizes_and_sorts_variants():
    products = [
        _p("Pilsner Malt 1 kg", "1 kg", 1.0, 2.5, pid=1),
        _p("Pilsner Malt 500 g", "500 g", 0.5, 1.5, pid=2),
        _p("Pilsner Malt 25 kg", "25 kg", 25.0, 38.5, pid=3),
        _p("Cascade 100 g", "100 g", 0.1, 4.0, category="hop", pid=4),
    ]
    groups = group_products_into_variants(products)
    by_name = {g["base_name"]: g for g in groups}

    assert set(by_name) == {"pilsner malt", "cascade"}
    pilsner = by_name["pilsner malt"]
    assert pilsner["variant_count"] == 3
    # Sorted ascending by package size value.
    assert [v["package_size_value"] for v in pilsner["variants"]] == [0.5, 1.0, 25.0]
    assert pilsner["price_min"] == 1.5 and pilsner["price_max"] == 38.5
    # Different category isn't merged.
    assert by_name["cascade"]["variant_count"] == 1


def test_same_name_different_supplier_not_merged():
    products = [
        _p("Pilsner Malt 1 kg", "1 kg", 1.0, 2.5, supplier_id=1, pid=1),
        _p("Pilsner Malt 1 kg", "1 kg", 1.0, 2.7, supplier_id=2, pid=2),
    ]
    groups = group_products_into_variants(products)
    assert len(groups) == 2


def test_grouped_endpoint(client, db_session):
    supplier = ScrapingSupplier(
        name="VariantTest Co", website_url="http://x", country_code="SK", currency="EUR"
    )
    db_session.add(supplier)
    db_session.flush()
    for name, size, val, price in [
        ("Munich Malt 1 kg", "1 kg", 1.0, 3.0),
        ("Munich Malt 5 kg", "5 kg", 5.0, 12.0),
    ]:
        db_session.add(
            SupplierProduct(
                supplier_id=supplier.id,
                product_url=f"http://x/{name}",
                name=name,
                category="fermentable",
                package_size=size,
                package_size_value=val,
                price=price,
                in_stock=True,
            )
        )
    db_session.commit()

    resp = client.get(
        "/supplier-products/grouped", params={"supplier_id": supplier.id}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 1
    group = body["products"][0]
    assert group["base_name"] == "munich malt"
    assert group["variant_count"] == 2


def test_grouped_route_not_shadowed_by_product_id(client):
    # Must resolve to the grouped route, not /supplier-products/{product_id}.
    resp = client.get("/supplier-products/grouped")
    assert resp.status_code == 200
    assert "products" in resp.json()
