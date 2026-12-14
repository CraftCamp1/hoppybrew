"""Storing our category tree and tags on supplier products (#711).

``modules/product_taxonomy.py`` decides (pure functions); this module puts
the result on ``supplier_products`` (``taxonomy_*`` columns) and
``supplier_product_tags``, and reads the tree with product counts back.

Every writer of a supplier product calls ``apply_taxonomy`` after setting
the name, the coarse category and ``product_data`` (the catalogue scraper on
every upsert, the older scrapers, the CSV import). ``reclassify`` brings
rows classified by older rules up to date (``tools/reclassify_products.py``).

No FastAPI here; the session is passed in.
"""

from __future__ import annotations

from typing import Dict, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Query, Session

import Database.Models.Suppliers as supplier_models
from modules.product_taxonomy import CLASSIFIER_VERSION, classify, tree_with_counts


def shop_category_path(row) -> Optional[str]:
    data = row.product_data
    if isinstance(data, dict):
        path = data.get("shop_category_path")
        return str(path) if path else None
    return None


def apply_taxonomy(row) -> bool:
    """Classify one product and store the result on it. Returns whether
    anything changed. The caller commits."""
    result = classify(row.name, shop_category_path(row), row.category)
    changed = False
    for attr, value in (
        ("taxonomy_category", result.category),
        ("taxonomy_subcategory", result.subcategory),
        ("taxonomy_source", result.source),
        ("taxonomy_version", CLASSIFIER_VERSION),
    ):
        if getattr(row, attr) != value:
            setattr(row, attr, value)
            changed = True
    wanted = set(result.tags)
    current = {tag_row.tag: tag_row for tag_row in row.tag_rows}
    for tag, tag_row in current.items():
        if tag not in wanted:
            row.tag_rows.remove(tag_row)
            changed = True
    for tag in sorted(wanted - set(current)):
        row.tag_rows.append(supplier_models.SupplierProductTag(tag=tag))
        changed = True
    return changed


def reclassify(db: Session, *, everything: bool = False, batch_size: int = 200) -> Dict[str, int]:
    """Classify the products not classified by the current rules (or all of
    them), committing in batches. Returns ``{"seen": n, "changed": m}``."""
    model = supplier_models.SupplierProduct
    query = db.query(model.id)
    if not everything:
        query = query.filter(or_(
            model.taxonomy_version.is_(None),
            model.taxonomy_version != CLASSIFIER_VERSION,
        ))
    ids = [row_id for (row_id,) in query.order_by(model.id).all()]
    seen = changed = 0
    for start in range(0, len(ids), batch_size):
        chunk = ids[start:start + batch_size]
        for row in db.query(model).filter(model.id.in_(chunk)).all():
            seen += 1
            if apply_taxonomy(row):
                changed += 1
        db.commit()
    return {"seen": seen, "changed": changed}


def category_tree(db: Session, products: Optional[Query] = None) -> Dict[str, object]:
    """Our tree with the number of products in each subcategory, and the tags
    with theirs. ``products`` narrows what is counted (a query over
    ``SupplierProduct``, e.g. listed products of one supplier).

    ``total`` is every product counted, classified or not (#787): the tree
    leaves out a product without a subcategory, so its counts can add up to
    less than the list shows, and "All products" must not."""
    model = supplier_models.SupplierProduct
    base = products if products is not None else db.query(model)
    ids = base.with_entities(model.id).subquery()
    total = db.query(func.count()).select_from(ids).scalar() or 0
    sub_counts = dict(
        db.query(model.taxonomy_subcategory, func.count(model.id))
        .filter(model.id.in_(db.query(ids.c.id)))
        .filter(model.taxonomy_subcategory.isnot(None))
        .group_by(model.taxonomy_subcategory)
        .all()
    )
    tag_model = supplier_models.SupplierProductTag
    tag_counts = dict(
        db.query(tag_model.tag, func.count(tag_model.product_id))
        .filter(tag_model.product_id.in_(db.query(ids.c.id)))
        .group_by(tag_model.tag)
        .all()
    )
    tree = tree_with_counts(sub_counts, tag_counts)
    tree["total"] = int(total)
    return tree
