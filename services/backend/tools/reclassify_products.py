"""Classify supplier products again with the current category rules (#711).

Migration ``0093_product_taxonomy`` classifies every product once and the
scraper classifies each product it writes, so this is only needed after a
release that changes the rules in ``modules/product_taxonomy.py`` (it bumps
``CLASSIFIER_VERSION``) when the brewer wants the new categories before the
next scrape. By default only rows classified by older rules are touched;
``--all`` does every row. ``--dry-run`` counts without writing.

Run it inside the app container::

    docker exec hoppybrew-app python -m tools.reclassify_products
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from database import get_session_local
from modules import product_taxonomy_service


def _parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m tools.reclassify_products",
        description="Classify supplier products with the current category rules.",
    )
    parser.add_argument("--all", action="store_true", help="every product, not only stale ones")
    parser.add_argument("--dry-run", action="store_true", help="count, write nothing")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    db = get_session_local()()
    try:
        if args.dry_run:
            # The same work in one transaction that is rolled back.
            db.commit = db.flush  # type: ignore[method-assign]
        counts = product_taxonomy_service.reclassify(db, everything=args.all)
        verb = "would change" if args.dry_run else "changed"
        print(f"{counts['seen']} product(s) looked at, {counts['changed']} {verb}.")
        return 0
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    sys.exit(main())
