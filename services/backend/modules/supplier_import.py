"""Shared upsert logic for supplier product imports.

Both ``/suppliers/{id}/import-csv`` and ``/suppliers/{id}/import-json`` parse
their own format into a list of normalized row dicts and then delegate here, so
the two paths can no longer drift. They previously did: only the CSV path
reconciled VAT-inclusive/exclusive price pairs, so importing the same data as
CSV vs JSON produced different stored prices (#306).

A normalized row is a plain dict with keys:
    name, url, sku, price (float|None), currency, category, image_url,
    manufacturer, extra_data (dict|None), in_stock (bool), stock_quantity
Format-specific parsing (CSV string prices, JSON typed values, currency
normalization) stays in each endpoint; everything below is shared.
"""


import Database.Models.Suppliers as supplier_models
from Database.timestamps import utc_now
from modules.product_taxonomy_service import apply_taxonomy

# Two prices are treated as VAT incl/excl variants of the same price when their
# ratio falls within common VAT bands.
_VAT_MIN_RATIO = 0.05
_VAT_MAX_RATIO = 0.25


def looks_like_vat_pair(a: float, b: float) -> bool:
    if a <= 0 or b <= 0:
        return False
    hi = max(a, b)
    lo = min(a, b)
    ratio = (hi / lo) - 1.0
    return _VAT_MIN_RATIO <= ratio <= _VAT_MAX_RATIO


def _lookup_existing(db, supplier_id, lookup_key, cache):
    existing = cache.get(lookup_key)
    if existing:
        return existing
    kind, value = lookup_key
    query = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id,
    )
    if kind == "sku":
        query = query.filter(
            supplier_models.SupplierProduct.external_product_id == value
        )
    elif kind == "url":
        query = query.filter(
            supplier_models.SupplierProduct.product_url == value
        )
    else:
        query = query.filter(supplier_models.SupplierProduct.name == value)
    existing = query.first()
    if existing:
        cache[lookup_key] = existing
    return existing


def upsert_product(db, supplier_id, fields, cache) -> str:
    """Create or update one SupplierProduct from a normalized ``fields`` dict.

    Returns ``"created"`` or ``"updated"``. The caller is expected to have
    already validated that name and url are present.
    """
    name = fields["name"]
    url = fields["url"]
    sku = fields.get("sku") or ""

    # Prefer stable keys: SKU/external id > URL > name.
    if sku:
        lookup_key = ("sku", sku)
    elif url:
        lookup_key = ("url", url)
    else:
        lookup_key = ("name", name)

    existing = _lookup_existing(db, supplier_id, lookup_key, cache)
    price = fields.get("price")

    product_data = {
        "supplier_id": supplier_id,
        "name": name,
        "category": fields.get("category") or None,
        "price": price,
        "currency": fields.get("currency") or "EUR",
        "product_url": url,
        "image_url": fields.get("image_url") or None,
        "manufacturer": fields.get("manufacturer") or None,
        "external_product_id": sku or None,
        # ``{}``, never ``None``: the column is JSON, so ``None`` was stored as
        # a JSON null that ``GET /supplier-products`` could not read (#591).
        "product_data": fields.get("extra_data") or {},
        "in_stock": fields.get("in_stock", True),
        "last_seen_at": utc_now(),
    }
    if fields.get("stock_quantity") is not None:
        product_data["stock_quantity"] = fields["stock_quantity"]

    if not existing:
        product_data["first_seen_at"] = utc_now()
        db_product = supplier_models.SupplierProduct(**product_data)
        apply_taxonomy(db_product)
        db.add(db_product)
        # Make the new row visible to later lookups this request (SessionLocal
        # uses autoflush=False).
        db.flush()
        cache[lookup_key] = db_product
        if sku:
            cache[("sku", sku)] = db_product
        if url:
            cache[("url", url)] = db_product
        cache[("name", name)] = db_product
        return "created"

    # --- update existing ---
    incoming_product_data = product_data.pop("product_data", None)

    # Reconcile a VAT-inclusive/exclusive price pair: keep the higher (incl) as
    # the canonical price, record both under product_data.pricing, and don't let
    # the generic setattr loop below overwrite it.
    if price is not None and existing.price is not None:
        existing_price = float(existing.price)
        if looks_like_vat_pair(existing_price, float(price)):
            hi = max(existing_price, float(price))
            lo = min(existing_price, float(price))
            existing.price = hi
            data = existing.product_data or {}
            if not isinstance(data, dict):
                data = {}
            data.setdefault("pricing", {})
            data["pricing"].update(
                {
                    "vat_included": hi,
                    "vat_excluded": lo,
                    "vat_rate_guess": round((hi / lo) - 1.0, 4),
                }
            )
            existing.product_data = data
            product_data["price"] = None

    for key, value in product_data.items():
        if value is not None:
            setattr(existing, key, value)

    if isinstance(incoming_product_data, dict) and incoming_product_data:
        current = existing.product_data or {}
        if not isinstance(current, dict):
            current = {}
        merged = dict(current)
        for k, v in incoming_product_data.items():
            if (
                k == "pricing"
                and isinstance(v, dict)
                and isinstance(merged.get(k), dict)
            ):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
        existing.product_data = merged
    elif existing.product_data is None:
        # A row an earlier import left as JSON null is mended on re-import.
        existing.product_data = {}
    apply_taxonomy(existing)

    return "updated"


def import_products(db, supplier_id, rows, start=1):
    """Upsert an iterable of normalized rows.

    Each item is a ``fields`` dict, or ``None`` for a row that couldn't be
    parsed into an object. Returns ``(imported, updated, errors)``. Per-row
    failures are collected into ``errors`` rather than aborting the import.
    """
    imported = 0
    updated = 0
    errors = []
    cache = {}
    for i, fields in enumerate(rows, start=start):
        try:
            if fields is None:
                errors.append(f"Row {i}: Not an object")
                continue
            if not fields.get("name"):
                errors.append(f"Row {i}: Missing product name")
                continue
            if not fields.get("url"):
                errors.append(f"Row {i}: Missing product url")
                continue
            if upsert_product(db, supplier_id, fields, cache) == "created":
                imported += 1
            else:
                updated += 1
        except Exception as e:
            errors.append(f"Row {i}: {str(e)}")
    return imported, updated, errors
