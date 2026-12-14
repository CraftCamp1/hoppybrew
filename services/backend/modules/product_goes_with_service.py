"""What goes with a product (#712): six to eight other products for the
product page, each with a one-line reason.

Two sources:

- **Bought together before**: other products on the same past order (an
  order is the wanted-list lines with the same shop and order number, #688).
- **The curated map** (``modules/product_goes_with.py``): for a keg, a
  coupler, a CO2 regulator, gas and beer line, keg seals and a sanitiser;
  for a tri-clamp ferrule, a clamp, a gasket and a valve of the same size.

Within each kind the candidates are ranked: bought together first, then
those that share the product's size or system tags, then typical ones (not
a seal or a spare suggested as "a coupler"), then in stock, then priced,
then from the same shop, then cheaper. The list takes the best ONE of each
kind, in the map's order: a short list of different things, not two
near-identical gaskets. Near-duplicates are skipped too: the same name once
sizes and packaging are taken out (the same gasket at another shop, or the
product itself elsewhere), or the same kind with the same connector size.
Sizes of the product itself, and products a shop no longer lists, are left
out.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from sqlalchemy.orm import Session, selectinload

import Database.Models.Suppliers as supplier_models
from Database.Models.stock_ledger import WantedItem
from modules.product_goes_with import SIZE_GROUPS, complements_of, fit, reason_line, typical, words_ok
from modules.product_taxonomy import normalise
from modules.product_variants import normalize_base_name
from modules.supplier_product_service import get_product

DEFAULT_LIMIT = 8
# Bought-together products outside the map, at most.
TOGETHER_MAX = 2

# Connector and container sizes: two of one kind with the same one are the
# same thing to a brewer (two 1.5" gaskets).
_CONNECTOR_TAGS: FrozenSet[str] = frozenset().union(*SIZE_GROUPS.values())
# Words that only say how much or how many, left out of the name compared.
_PACK_WORDS = frozenset({
    "ks", "kus", "kusov", "kusy", "pcs", "pc", "pack", "bal", "balenie", "db", "darab", "x",
    "mm", "cm", "m", "l", "ml", "g", "kg", "dkg", "inch", "in", "dn", "oz", "lb",
})
_SIZE_WORD = re.compile(r"^(?:\d+(?:mm|cm|m|l|ml|g|kg|dkg|ks|pcs|x|db)?|x\d+|dn\d+)$")


@dataclass
class Suggestion:
    product: supplier_models.SupplierProduct
    reason: str
    source: str  # "order" or "map"


def _eur(product) -> float:
    """The price in EUR, roughly, to say which is cheaper; no price is last."""
    from Services.currency_service import DEFAULT_RATES

    if product.price is None:
        return float("inf")
    rate = float(DEFAULT_RATES.get((product.currency or "EUR").upper(), 1))
    return float(product.price) * rate


def _group_key(product) -> Tuple[Optional[int], str]:
    """Sizes of one product share this: one card in the grouped view."""
    return product.supplier_id, normalize_base_name(product.name, product.package_size)


def _name_key(product) -> str:
    """The name without sizes and packaging, accents and shop: a gasket
    "50,5mm (1,5″)" and the same gasket "64mm (2″)", or at another shop,
    share it."""
    words = normalise(normalize_base_name(product.name, product.package_size)).split()
    return " ".join(w for w in words if w not in _PACK_WORDS and not _SIZE_WORD.match(w))


def _connector_key(product) -> Optional[Tuple[Optional[str], FrozenSet[str]]]:
    """The kind and connector size, when the product has a size."""
    sizes = frozenset(product.tags) & _CONNECTOR_TAGS
    return (product.taxonomy_subcategory, sizes) if sizes else None


def bought_together(db: Session, product_id: int) -> Counter:
    """How many past orders each other product shared with this one."""
    orders: Set[Tuple[Optional[int], str]] = {
        (supplier_id, ref)
        for supplier_id, ref in db.query(WantedItem.ordered_from_supplier_id, WantedItem.order_reference)
        .filter(WantedItem.product_id == product_id, WantedItem.order_reference.isnot(None))
    }
    together: Counter = Counter()
    if not orders:
        return together
    refs = {ref for _, ref in orders}
    seen: Set[Tuple[int, Optional[int], str]] = set()
    for other, supplier_id, ref in (
        db.query(WantedItem.product_id, WantedItem.ordered_from_supplier_id, WantedItem.order_reference)
        .filter(WantedItem.order_reference.in_(refs), WantedItem.product_id.isnot(None),
                WantedItem.product_id != product_id)
    ):
        if (supplier_id, ref) in orders and (other, supplier_id, ref) not in seen:
            seen.add((other, supplier_id, ref))
            together[other] += 1
    return together


def goes_with(db: Session, product_id: int, *, limit: int = DEFAULT_LIMIT) -> List[Suggestion]:
    """Up to ``limit`` products that go with this one, best first.

    Raises ``ProductNotFound`` for an unknown product.
    """
    SP = supplier_models.SupplierProduct
    base = get_product(db, product_id)
    base_tags = frozenset(base.tags)
    base_group = _group_key(base)
    together = bought_together(db, base.id)
    links = complements_of(base.taxonomy_subcategory)

    targets = {link.subcategory for link in links}
    query = db.query(SP).options(selectinload(SP.tag_rows)).filter(
        SP.id != base.id, SP.disappeared_at.is_(None))
    candidates = query.filter(SP.taxonomy_subcategory.in_(targets)).all() if targets else []
    by_kind: Dict[str, List[supplier_models.SupplierProduct]] = {}
    for candidate in candidates:
        by_kind.setdefault(candidate.taxonomy_subcategory, []).append(candidate)

    def rank(link, candidate, shared) -> tuple:
        return (
            -together.get(candidate.id, 0),
            -len(shared),
            not typical(link, candidate.name, candidate.taxonomy_subcategory),
            not candidate.in_stock,
            candidate.price is None,
            candidate.supplier_id != base.supplier_id,
            _eur(candidate),
            candidate.name or "",
        )

    # Each link's candidates that fit, best first.
    ranked: List[List[Tuple[supplier_models.SupplierProduct, str]]] = []
    for link in links:
        fitting = []
        for candidate in by_kind.get(link.subcategory, []):
            shared = fit(link, base_tags, frozenset(candidate.tags))
            if shared is None or not words_ok(link, candidate.name):
                continue
            fitting.append((rank(link, candidate, shared), candidate, reason_line(link, shared)))
        fitting.sort(key=lambda item: item[0])
        ranked.append([(candidate, reason) for _, candidate, reason in fitting])

    picked: List[Suggestion] = []
    used_ids: Set[int] = set()
    used_groups = {base_group}
    # The product itself at another shop is not a suggestion either.
    used_names = {_name_key(base)} - {""}
    used_kinds: Set[str] = set()
    used_connectors: Set[Tuple[Optional[str], FrozenSet[str]]] = set()

    def take(candidate, reason, source) -> bool:
        group = _group_key(candidate)
        name = _name_key(candidate)
        kind = candidate.taxonomy_subcategory
        connector = _connector_key(candidate)
        if (candidate.id in used_ids or group in used_groups or (name and name in used_names)
                or (kind and kind in used_kinds) or (connector and connector in used_connectors)):
            return False
        used_ids.add(candidate.id)
        used_groups.add(group)
        if name:
            used_names.add(name)
        if kind:
            used_kinds.add(kind)
        if connector:
            used_connectors.add(connector)
        picked.append(Suggestion(candidate, reason, source))
        return True

    # Bought together before, outside the map (inside it, the ranking
    # already puts them first).
    mapped_ids = {c.id for c in candidates}
    outside = [pid for pid, _ in together.most_common() if pid not in mapped_ids]
    if outside:
        rows = {p.id: p for p in query.filter(SP.id.in_(outside)).all()}
        for pid in outside[:TOGETHER_MAX]:
            if pid in rows:
                take(rows[pid], "Bought together before", "order")

    # The best one of each kind, in the map's order; a near-duplicate of one
    # already taken gives way to the next of its kind.
    for kind in ranked:
        if len(picked) >= limit:
            break
        for candidate, reason in kind:
            if together.get(candidate.id):
                reason = f"{reason} · bought together before"
            if take(candidate, reason, "order" if together.get(candidate.id) else "map"):
                break
    return picked[:limit]
