"""Our categories and tags stored on supplier products (#711).

Every writer classifies what it writes: the catalogue scraper on create and
on update, the CSV import. The tags live one row each in
``supplier_product_tags`` and go with their product. ``reclassify`` brings
rows of older rules up to date; ``category_tree`` counts.
"""

from decimal import Decimal

import Database.Models.Suppliers as models
from modules import product_taxonomy_service as service
from modules.product_taxonomy import CLASSIFIER_VERSION
from modules.supplier_catalogue_service import CatalogueSync
from modules.supplier_import import import_products


def _supplier(db, name="Example Homebrew Shop"):
    supplier = models.ScrapingSupplier(name=name, website_url="https://shop.example.com", country_code="SK")
    db.add(supplier)
    db.commit()
    return supplier


def _item(**overrides):
    item = {
        "name": "Tesnenie silikónové Tri Clamp 50,5mm (1,5″)",
        "url": "https://shop.example/tc-gasket/", "external_id": "77", "sku": None,
        "category": "equipment",
        "category_path": "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob",
        "price": Decimal("1.90"), "currency": "EUR", "package_size": None, "package_unit": None,
        "package_size_value": None, "in_stock": True, "availability": None, "image_url": None,
        "description": None, "manufacturer": None, "extra": {},
    }
    item.update(overrides)
    return item


def _tags(db, product_id):
    rows = db.query(models.SupplierProductTag).filter_by(product_id=product_id).order_by(
        models.SupplierProductTag.tag).all()
    return [row.tag for row in rows]


def test_the_scraper_classifies_a_new_product(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.flush()
    row = db_session.query(models.SupplierProduct).one()
    assert (row.taxonomy_category, row.taxonomy_subcategory) == ("seals-parts", "seals")
    assert row.taxonomy_source == "name"
    assert row.taxonomy_version == CLASSIFIER_VERSION
    assert row.category == "equipment"  # the coarse category keeps its meaning
    assert _tags(db_session, row.id) == ["silicone", "tc-1.5", "tri-clamp"]
    assert row.tags == ["silicone", "tc-1.5", "tri-clamp"]


def test_the_scraper_classifies_again_when_the_product_changes(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.flush()
    sync = CatalogueSync(db_session, supplier.id)
    result = sync.upsert(_item(name="Nerezová objímka Tri-Clamp 64mm (2″)"))
    sync.flush()
    assert result == "updated"
    row = db_session.query(models.SupplierProduct).one()
    assert row.taxonomy_subcategory == "tri-clamp"
    assert _tags(db_session, row.id) == ["stainless", "tc-2", "tri-clamp"]


def test_an_unchanged_product_stays_unchanged(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.flush()
    sync = CatalogueSync(db_session, supplier.id)
    assert sync.upsert(_item()) == "unchanged"


def test_the_csv_import_classifies(db_session):
    supplier = _supplier(db_session, "Other Example Shop")
    imported, updated, errors = import_products(db_session, supplier.id, [
        {"name": "CASCADE Pelety", "category": "hop", "price": 4.5,
         "url": "https://other-shop.example.com/cascade"},
    ])
    db_session.commit()
    assert errors == [] and imported == 1
    row = db_session.query(models.SupplierProduct).one()
    assert row.taxonomy_subcategory == "hops"


def test_tags_go_with_their_product(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.flush()
    row = db_session.query(models.SupplierProduct).one()
    db_session.delete(row)
    db_session.commit()
    assert db_session.query(models.SupplierProductTag).count() == 0


def test_reclassify_takes_rows_of_older_rules_only_unless_asked(db_session):
    supplier = _supplier(db_session)
    fresh = models.SupplierProduct(supplier_id=supplier.id, name="Citra pelety", category="hop",
                                   product_url="https://x/1", product_data={})
    stale = models.SupplierProduct(supplier_id=supplier.id, name="NARÁŽAČ PLOCHÝ (A-TYPE)",
                                   category="equipment", product_url="https://x/2",
                                   product_data={"shop_category_path": "Narážače > Narážače na KEG sudy"})
    db_session.add_all([fresh, stale])
    db_session.commit()
    service.apply_taxonomy(fresh)
    db_session.commit()

    assert service.reclassify(db_session) == {"seen": 1, "changed": 1}
    db_session.refresh(stale)
    assert stale.taxonomy_subcategory == "couplers"
    assert _tags(db_session, stale.id) == ["keg-a"]
    assert service.reclassify(db_session) == {"seen": 0, "changed": 0}
    assert service.reclassify(db_session, everything=True) == {"seen": 2, "changed": 0}


def test_category_tree_counts_products_and_tags(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.upsert(_item(name="Nerezová objímka Tri-Clamp 50,5mm (1,5″)", external_id="78",
                      url="https://shop.example/tc-clamp/"))
    sync.upsert(_item(name="Citra pelety 50G", external_id="79", url="https://shop.example/citra/",
                      category="hop", category_path="Varenie piva > Chmeľ"))
    sync.flush()
    tree = service.category_tree(db_session)
    by_key = {c["key"]: c for c in tree["categories"]}
    assert set(by_key) == {"seals-parts", "fittings", "ingredients"}
    assert by_key["fittings"]["subcategories"] == [{"key": "tri-clamp", "label": "Tri-clamp", "count": 1}]
    tags = {t["key"]: t["count"] for t in tree["tags"]}
    assert tags["tc-1.5"] == 2 and tags["tri-clamp"] == 2

    hops_only = db_session.query(models.SupplierProduct).filter(models.SupplierProduct.category == "hop")
    narrowed = service.category_tree(db_session, hops_only)
    assert [c["key"] for c in narrowed["categories"]] == ["ingredients"]
    assert narrowed["tags"] == []
