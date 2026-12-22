"""Refresh the styles: text and source links from the guideline pages, and
the cider and perry styles from the list that comes with HoppyBrew.

Run it inside the app container; it needs no admin password and no open API
port, only the database the app is already configured for::

    docker exec hoppybrew-app python -m tools.refresh_beer_styles --dry-run
    docker exec hoppybrew-app python -m tools.refresh_beer_styles

``--dry-run`` does the whole thing and rolls back, so the counts it prints
are the counts a real run would produce. Take a database dump before the real
run: it rewrites the text of every style the sources describe.

Options:
    --source ba|wbc|bjcp|bjcp_cider|all
                               which sources to refresh (default: all)
    --dry-run                  roll back instead of committing
    --from-file SOURCE=PATH    read a saved page instead of fetching it
    --show NAME                print one style's text before and after
    --force                    write even if a page parsed short (see below)

Without --force the refresh refuses to write a source whose page parsed to
far fewer styles than the database holds, or whose styles came back without
text: a page behind a challenge or with changed markup would otherwise blank
every row. Use it only when an edition genuinely dropped styles.

``bjcp`` (the links of the BJCP 2021 rows) and ``bjcp_cider`` (the BJCP 2025
cider and perry styles: numbers and links, no text) are read from files in
the image, so they need no network.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

import Database.Models as models
from database import get_session_local
from Services.style_scrapers import ba, bjcp, bjcp_cider, wbc
from Services.style_scrapers.refresh import ALL_SOURCES, FETCHED_SOURCES, refresh

SOURCE_KEYS = ALL_SOURCES
_SECTIONS = (
    ("description", "Description"),
    ("appearance", "Appearance"),
    ("aroma", "Aroma"),
    ("flavor", "Flavor"),
    ("mouthfeel", "Mouthfeel"),
    ("comments", "Comments"),
    ("source_url", "Source"),
    ("style_code", "Style code"),
)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m tools.refresh_beer_styles",
        description="Refresh style text, numbers and source links from the guideline sources.",
    )
    parser.add_argument(
        "--source",
        default="all",
        choices=("all",) + SOURCE_KEYS,
        help="which source to refresh (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the counts and roll back without writing",
    )
    parser.add_argument(
        "--from-file",
        action="append",
        default=[],
        metavar="SOURCE=PATH",
        help="read a saved page instead of fetching it, e.g. ba=/tmp/ba.html",
    )
    parser.add_argument(
        "--show",
        action="append",
        default=[],
        metavar="NAME",
        help="print this style's text before and after (repeatable)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="write even when a page parsed short of what the database holds",
    )
    return parser.parse_args(argv)


def _page_files(pairs: list[str]) -> dict:
    files = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--from-file wants SOURCE=PATH, got {pair!r}")
        key, path = pair.split("=", 1)
        if key not in FETCHED_SOURCES:
            raise SystemExit(f"--from-file source must be one of {FETCHED_SOURCES}")
        with open(path, encoding="utf-8", errors="replace") as handle:
            files[key] = handle.read()
    return files


def _snapshot(db, names: list[str]) -> dict:
    """The text of the named styles, for printing a before/after."""
    snapshot = {}
    for name in names:
        rows = (
            db.query(models.BeerStyle)
            .filter(models.BeerStyle.name.ilike(name))
            .order_by(models.BeerStyle.id)
            .all()
        )
        for row in rows:
            snapshot[row.id] = {
                "name": row.name,
                **{column: getattr(row, column) for column, _ in _SECTIONS},
            }
    return snapshot


def _print_diff(before: dict, after: dict) -> None:
    for style_id, old in before.items():
        new = after.get(style_id, {})
        print(f"\n--- /beer-styles/{style_id} {old['name']}")
        for column, label in _SECTIONS:
            was, now = old.get(column), new.get(column)
            if was == now:
                print(f"    {label}: unchanged")
                continue
            print(f"    {label}:")
            print(f"      before: {was if was is not None else '(none)'}")
            print(f"      after:  {now if now is not None else '(none)'}")


def _source_label(key: str) -> str:
    return {
        "ba": ba.SOURCE_NAME,
        "wbc": wbc.SOURCE_NAME,
        "bjcp": bjcp.SOURCE_NAME,
        "bjcp_cider": bjcp_cider.SOURCE_NAME,
    }[key]


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    sources = SOURCE_KEYS if args.source == "all" else (args.source,)
    pages = _page_files(args.from_file)

    print("Refreshing: " + ", ".join(_source_label(key) for key in sources))
    if args.dry_run:
        print("Dry run: nothing will be written.")

    db = get_session_local()()
    try:
        before = _snapshot(db, args.show) if args.show else {}
        report = refresh(
            db,
            sources=sources,
            force=args.force,
            ba_html=pages.get("ba"),
            wbc_html=pages.get("wbc"),
        )
        db.flush()
        after = _snapshot(db, args.show) if args.show else {}

        print("")
        for result in report.results:
            print("  " + result.summary())
        for error in report.errors:
            print("  FAILED " + error)
        print(
            f"\nTotals: {report.inserted} inserted, {report.updated} updated, "
            f"{report.unchanged} unchanged"
        )
        if before:
            _print_diff(before, after)

        if args.dry_run:
            db.rollback()
            print("\nRolled back (dry run).")
        elif report.results:
            db.commit()
            print("\nCommitted.")
        else:
            db.rollback()
            print("\nNothing written.")
        return 0 if report.ok else 1
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
