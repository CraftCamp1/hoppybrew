#!/usr/bin/env python3
"""Verify (or sync) that all version sources agree (issues #131, #327).

Source of truth: the repo-root ``VERSION`` file. Consumers that must match it:
  - ``services/backend/VERSION``            (read by the FastAPI app)
  - ``services/nuxt3-shadcn/package.json``  ("version", baked into the UI)
  - ``package.json``                        ("version", the repo's own manifest)

The root ``package.json`` was missing from this list until #327:
``bump-version.sh`` wrote it, nothing checked it, and it sat at 1.1.0 while
everything else said 1.1.1 and this script printed "All version sources agree".
So the check now also looks for what it has *not* been told about: a
``VERSION`` file, or a ``package.json`` with a "version", anywhere in the tree
that is not in ``CONSUMERS`` is a failure, not a blind spot.

Usage:
  python scripts/check_versions.py          # verify; exit 1 on drift (CI guard)
  python scripts/check_versions.py --sync   # rewrite consumers from VERSION
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CANONICAL = "VERSION"
# Paths relative to the repo root. A ``package.json`` is read through its
# "version" key; anything else is a file holding the version and nothing more.
CONSUMERS = (
    "services/backend/VERSION",
    "services/nuxt3-shadcn/package.json",
    "package.json",
)

# Never looked into when searching for version sources nobody listed:
# dependencies, build output and tool state, none of it ours.
SKIPPED_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build"}


def read_version(path: Path) -> str:
    """The version ``path`` declares ("" if it declares none)."""
    text = path.read_text(encoding="utf-8")
    if path.name == "package.json":
        return str(json.loads(text).get("version", "")).strip()
    return text.strip()


def write_version(path: Path, version: str) -> None:
    if path.name != "package.json":
        path.write_text(version + "\n", encoding="utf-8")
        return
    # Targeted replace to preserve package.json formatting.
    text = path.read_text(encoding="utf-8")
    new_text, replaced = re.subn(
        r'("version"\s*:\s*")[^"]*(")',
        rf"\g<1>{version}\g<2>",
        text,
        count=1,
    )
    if not replaced:
        raise SystemExit(f'{path}: no "version" key to update')
    path.write_text(new_text, encoding="utf-8")


def unlisted_sources(root: Path) -> list[str]:
    """Version sources in the tree that ``CONSUMERS`` does not name."""
    listed = {CANONICAL, *CONSUMERS}
    found = []
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = [
            d for d in subdirs if d not in SKIPPED_DIRS and not d.startswith(".")
        ]
        for name in files:
            if name not in ("VERSION", "package.json"):
                continue
            path = Path(directory) / name
            relative = path.relative_to(root).as_posix()
            if relative in listed:
                continue
            try:
                declares = bool(read_version(path))
            except (OSError, ValueError):
                declares = False  # unreadable or not JSON: not a version source
            if declares:
                found.append(relative)
    return sorted(found)


def main(argv: list[str], root: Path = ROOT) -> int:
    version = read_version(root / CANONICAL)

    if "--sync" in argv:
        for consumer in CONSUMERS:
            write_version(root / consumer, version)
        print(f"Synced all version sources to {version}")
        return 0

    sources = {CANONICAL: version}
    for consumer in CONSUMERS:
        sources[consumer] = read_version(root / consumer)
    drifted = {name for name, val in sources.items() if val != version}
    unlisted = unlisted_sources(root)

    if drifted:
        print("Version drift detected:")
        for name, val in sources.items():
            marker = "  <- mismatch" if name in drifted else ""
            print(f"  {name}: {val or '(none)'}{marker}")
        print("\nFix with: python scripts/check_versions.py --sync")
    if unlisted:
        print("Version sources this check does not know about:")
        for name in unlisted:
            print(f"  {name}: {read_version(root / name)}")
        print("\nAdd them to CONSUMERS in scripts/check_versions.py.")
    if drifted or unlisted:
        return 1

    print(f"All {len(sources)} version sources agree: {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
