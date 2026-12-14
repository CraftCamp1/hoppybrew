"""Dedupe supplier products by URL and add uniqueness constraint.

Revision ID: 0026_dedupe_supplier_products
Revises: 0025_seed_press_ferm
Create Date: 2025-12-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
import json
from decimal import Decimal
from typing import Any, Optional


revision = "0026_dedupe_supplier_products"
down_revision = "0025_seed_press_ferm"
branch_labels = None
depends_on = None


def _is_bad_image_url(url: Optional[str]) -> bool:
    if not url:
        return True
    u = str(url).strip().lower()
    if not u:
        return True
    if u.startswith("data:") or "data:image" in u:
        return True
    if u.endswith(".svg"):
        return True
    if "woocommerce-placeholder" in u:
        return True
    return False


def _looks_like_vat_pair(a: Decimal, b: Decimal) -> bool:
    if not a or not b:
        return False
    if a <= 0 or b <= 0:
        return False
    hi = max(a, b)
    lo = min(a, b)
    ratio = (hi / lo) - Decimal("1")
    return Decimal("0.05") <= ratio <= Decimal("0.25")


def _safe_json(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
            if isinstance(decoded, dict):
                return decoded
        except Exception:
            return {}
    return {}


def upgrade() -> None:
    bind = op.get_bind()

    dup_groups = bind.execute(
        sa.text(
            """
            SELECT supplier_id, product_url, array_agg(id ORDER BY id) AS ids
            FROM supplier_products
            GROUP BY supplier_id, product_url
            HAVING count(*) > 1
            """
        )
    ).fetchall()

    for _supplier_id, _product_url, ids in dup_groups:
        rows = (
            bind.execute(
                sa.text(
                    """
                    SELECT
                        id,
                        external_product_id,
                        name,
                        manufacturer,
                        category,
                        price,
                        currency,
                        package_size,
                        package_unit,
                        package_size_value,
                        price_per_unit,
                        alpha_acid,
                        harvest_year,
                        ebc_color,
                        description,
                        product_data,
                        image_url,
                        match_status,
                        match_confidence,
                        manually_reviewed,
                        matched_item_type,
                        matched_item_id,
                        library_fermentable_id,
                        library_hop_id,
                        library_yeast_id
                    FROM supplier_products
                    WHERE id IN :ids
                    """
                ).bindparams(sa.bindparam("ids", expanding=True)),
                {"ids": list(ids)},
            )
            .mappings()
            .all()
        )

        if not rows:
            continue

        def score(r: dict[str, Any]) -> int:
            s = 0
            if r.get("external_product_id"):
                s += 50
            if (
                r.get("matched_item_id")
                or r.get("library_hop_id")
                or r.get("library_fermentable_id")
                or r.get("library_yeast_id")
            ):
                s += 40
            if r.get("match_status") and r.get("match_status") != "pending":
                s += 20
            if r.get("description"):
                s += min(len(str(r.get("description"))), 500) // 10
            if r.get("package_size_value") is not None or r.get("package_size"):
                s += 10
            if r.get("price") is not None:
                s += 5
            if not _is_bad_image_url(r.get("image_url")):
                s += 10
            if r.get("manually_reviewed"):
                s += 10
            return s

        canonical = max(rows, key=score)
        canonical_id = int(canonical["id"])

        merged: dict[str, Any] = dict(canonical)
        merged_product_data = _safe_json(canonical.get("product_data"))

        prices: list[Decimal] = []
        for r in rows:
            if r.get("price") is not None:
                prices.append(Decimal(str(r["price"])))

            for key in [
                "external_product_id",
                "manufacturer",
                "category",
                "package_size",
                "package_unit",
                "package_size_value",
                "price_per_unit",
                "alpha_acid",
                "harvest_year",
                "ebc_color",
                "currency",
                "match_status",
                "match_confidence",
                "matched_item_type",
                "matched_item_id",
                "library_fermentable_id",
                "library_hop_id",
                "library_yeast_id",
            ]:
                if merged.get(key) is None and r.get(key) is not None:
                    merged[key] = r.get(key)

            if r.get("description"):
                if not merged.get("description") or len(str(r["description"])) > len(
                    str(merged.get("description") or "")
                ):
                    merged["description"] = r.get("description")

            if _is_bad_image_url(merged.get("image_url")) and not _is_bad_image_url(
                r.get("image_url")
            ):
                merged["image_url"] = r.get("image_url")

            incoming_data = _safe_json(r.get("product_data"))
            if incoming_data:
                for k, v in incoming_data.items():
                    if k not in merged_product_data or merged_product_data.get(k) in (
                        None,
                        "",
                        [],
                        {},
                    ):
                        merged_product_data[k] = v
                    elif (
                        k == "pricing"
                        and isinstance(v, dict)
                        and isinstance(merged_product_data.get(k), dict)
                    ):
                        merged_product_data[k] = {**merged_product_data[k], **v}

        if prices:
            hi = max(prices)
            merged["price"] = hi
            if len(set(prices)) >= 2:
                lo = min(prices)
                if _looks_like_vat_pair(hi, lo):
                    merged_product_data.setdefault("pricing", {})
                    merged_product_data["pricing"].update(
                        {
                            "vat_included": float(hi),
                            "vat_excluded": float(lo),
                            "vat_rate_guess": float((hi / lo) - Decimal("1")),
                        }
                    )

        bind.execute(
            sa.text(
                """
                UPDATE supplier_products
                SET
                    external_product_id = :external_product_id,
                    manufacturer = :manufacturer,
                    category = :category,
                    price = :price,
                    currency = :currency,
                    package_size = :package_size,
                    package_unit = :package_unit,
                    package_size_value = :package_size_value,
                    price_per_unit = :price_per_unit,
                    alpha_acid = :alpha_acid,
                    harvest_year = :harvest_year,
                    ebc_color = :ebc_color,
                    description = :description,
                    product_data = CAST(:product_data AS JSON),
                    image_url = :image_url,
                    match_status = :match_status,
                    match_confidence = :match_confidence,
                    manually_reviewed = :manually_reviewed,
                    matched_item_type = :matched_item_type,
                    matched_item_id = :matched_item_id,
                    library_fermentable_id = :library_fermentable_id,
                    library_hop_id = :library_hop_id,
                    library_yeast_id = :library_yeast_id
                WHERE id = :id
                """
            ),
            {
                "id": canonical_id,
                "external_product_id": merged.get("external_product_id"),
                "manufacturer": merged.get("manufacturer"),
                "category": merged.get("category"),
                "price": merged.get("price"),
                "currency": merged.get("currency"),
                "package_size": merged.get("package_size"),
                "package_unit": merged.get("package_unit"),
                "package_size_value": merged.get("package_size_value"),
                "price_per_unit": merged.get("price_per_unit"),
                "alpha_acid": merged.get("alpha_acid"),
                "harvest_year": merged.get("harvest_year"),
                "ebc_color": merged.get("ebc_color"),
                "description": merged.get("description"),
                "product_data": json.dumps(merged_product_data) if merged_product_data else None,
                "image_url": merged.get("image_url"),
                "match_status": merged.get("match_status"),
                "match_confidence": merged.get("match_confidence"),
                "manually_reviewed": merged.get("manually_reviewed"),
                "matched_item_type": merged.get("matched_item_type"),
                "matched_item_id": merged.get("matched_item_id"),
                "library_fermentable_id": merged.get("library_fermentable_id"),
                "library_hop_id": merged.get("library_hop_id"),
                "library_yeast_id": merged.get("library_yeast_id"),
            },
        )

        duplicate_ids = [int(x) for x in ids if int(x) != canonical_id]
        if not duplicate_ids:
            continue

        bind.execute(
            sa.text(
                "UPDATE product_price_history SET product_id = :keep WHERE product_id IN :dups"
            ).bindparams(sa.bindparam("dups", expanding=True)),
            {"keep": canonical_id, "dups": duplicate_ids},
        )
        bind.execute(
            sa.text("UPDATE stock_items SET product_id = :keep WHERE product_id IN :dups").bindparams(
                sa.bindparam("dups", expanding=True)
            ),
            {"keep": canonical_id, "dups": duplicate_ids},
        )
        bind.execute(
            sa.text(
                "UPDATE wanted_items SET product_id = :keep WHERE product_id IN :dups"
            ).bindparams(sa.bindparam("dups", expanding=True)),
            {"keep": canonical_id, "dups": duplicate_ids},
        )
        bind.execute(
            sa.text(
                "UPDATE ingredient_substitute_entries SET supplier_product_id = :keep WHERE supplier_product_id IN :dups"
            ).bindparams(sa.bindparam("dups", expanding=True)),
            {"keep": canonical_id, "dups": duplicate_ids},
        )
        bind.execute(
            sa.text("DELETE FROM supplier_products WHERE id IN :dups").bindparams(
                sa.bindparam("dups", expanding=True)
            ),
            {"dups": duplicate_ids},
        )

    op.create_unique_constraint(
        "uq_supplier_products_supplier_id_product_url",
        "supplier_products",
        ["supplier_id", "product_url"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_supplier_products_supplier_id_product_url",
        "supplier_products",
        type_="unique",
    )
