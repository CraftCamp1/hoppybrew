#!/usr/bin/env python3
"""Rebuild the trimmed BA / WBC guideline fixtures used by the parser tests.

The committed fixtures are a handful of style blocks lifted out of the live
pages, not the pages themselves (those are ~515 KB each and carry the whole
site chrome). Run this when a page's markup changes and the parser tests need
to see the new shape:

    curl -o /tmp/ba.html  https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/
    curl -o /tmp/wbc.html https://www.worldbeercup.org/compete/beer-styles/
    python services/backend/tests/fixtures/rebuild_style_fixtures.py /tmp/ba.html /tmp/wbc.html

The styles kept here are the ones the tests need: a style with every text
field and all six numbers, a lager, a style whose colour is prose and has no
SRM, a style with no numbers at all, a parent category with lettered
sub-styles, the renumbered Biere de Garde, the duplicated anchor 70, a cider
(for the apple/tannin headings, and for an alcohol range that is only in its
notes), Other Strong Beer, whose alcohol is the open-ended "6.4%+ (8%+)", and
two more open ends written with a sign instead: a non-alcohol beer ("<0.4% abw
(<0.5% abv)", a ceiling) and a barrel-aged strong beer (">6.4% (>8.0%)", a
floor).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FIXTURES = Path(__file__).parent

# BA: anchor ids, in the order they should appear in the fixture.
BA_ANCHORS = [
    "870",  # Classic Irish-Style Dry Stout - colour is prose, no SRM/EBC
    "936",  # New Zealand-Style India Pale Ale - every field, every number
    "909",  # German-Style Pilsener - a lager
    "871",  # Coffee Beer - text only, no numbers at all
]

# WBC: heading anchors. Parent headings pull their lettered children with them.
# These are the 2026 edition's numbers: see README.md before rebuilding from
# the live page, which has since moved on to the 2027 edition.
WBC_ANCHORS = ["15", "21", "32", "65", "70", "77", "112", "201"]


def _ba_blocks(html: str) -> list[tuple[str, str, str]]:
    """Return (anchor, origin heading, raw div.beer-style) for every BA style.

    The page mixes single and double quotes in its attributes, hence the
    quote-agnostic patterns here. The parsers themselves go through
    BeautifulSoup and never see this.
    """
    out = []
    origin = None
    pattern = re.compile(
        r"<h2[^>]*class=['\"]origin[^'\"]*['\"][^>]*>(?P<origin>.*?)</h2>"
        r"|(?P<block><div[^>]*class=['\"]beer-style['\"][^>]*>.*?</div>)",
        re.S,
    )
    for m in pattern.finditer(html):
        if m.group("origin") is not None:
            origin = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group("origin"))).strip()
            continue
        block = m.group("block")
        anchor = re.search(r"<ul[^>]*class=['\"]list-with-heading['\"][^>]*id=['\"](\d+)['\"]", block)
        if anchor:
            out.append((anchor.group(1), origin, block))
    return out


def build_ba(src: Path) -> str:
    html = src.read_text(encoding="utf-8", errors="replace")
    blocks = {a: (origin, block) for a, origin, block in _ba_blocks(html)}
    missing = [a for a in BA_ANCHORS if a not in blocks]
    if missing:
        raise SystemExit(f"BA anchors not found on the page: {missing}")

    parts = [
        "<!-- Trimmed excerpt of",
        "     https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/",
        "     Kept only for the parser tests. Rebuild with rebuild_style_fixtures.py. -->",
        "<section id=\"beer-styles\" class=\"container\">",
    ]
    last_origin = None
    for anchor in BA_ANCHORS:
        origin, block = blocks[anchor]
        if origin != last_origin:
            if last_origin is not None:
                parts.append("</div>")
            parts.append("<div class='beer-style-group'>")
            parts.append(f"<h2 class='origin block-heading'>{origin}</h2>")
            last_origin = origin
        parts.append(block)
    parts.append("</div>")
    parts.append("</section>")
    return "\n".join(parts) + "\n"


def build_wbc(src: Path) -> str:
    html = src.read_text(encoding="utf-8", errors="replace")

    # The table of contents, where the group (Lager / Ale / Cider) lives.
    toc = []
    for m in re.finditer(
        r"<h2 id='(group-\d+)'>(.*?)</h2>.*?(<div class='beer-style-toc-group'>.*?</div>)",
        html,
        re.S,
    ):
        group_id, label, body = m.group(1), m.group(2), m.group(3)
        # Walk origins and links in document order so each kept link keeps the
        # origin heading it sits under - the parser reads the origin from here.
        items = []
        origin = None
        origin_written = None
        for node in re.finditer(
            r"<li class='origin[^']*'>(?P<origin>.*?)</li>"
            r"|<a href='#(?P<anchor>[0-9a-z]+)'>(?P<label>[^<]*)</a>",
            body,
            re.S,
        ):
            if node.group("origin") is not None:
                origin = re.sub(r"\s+", " ", node.group("origin")).strip()
                continue
            anchor = node.group("anchor")
            if not (
                anchor in WBC_ANCHORS
                or any(anchor.startswith(p) and anchor != p for p in WBC_ANCHORS)
            ):
                continue
            if origin and origin != origin_written:
                items.append(f"<li class='origin'>{origin}</li>")
                origin_written = origin
            items.append(
                f"<li class='beer-parent-category'>"
                f"<a href='#{anchor}'>{node.group('label')}</a></li>"
            )
        if not items:
            continue
        toc.append(
            f"<h2 id='{group_id}'>{label}</h2>"
            f"<div class='beer-style-toc-group'><ol class='simple beer-category'>"
            + "".join(items)
            + "</ol></div>"
        )

    # The descriptions: every heading plus the descriptors div that follows it.
    heads = list(
        re.finditer(
            r"<(h3|h4)([^>]*(?:beer-style-heading|sub-style-heading)[^>]*)>(.*?)</\1>",
            html,
            re.S,
        )
    )
    body = []
    seen = set()
    for i, m in enumerate(heads):
        anchor_match = re.search(r"id='([^']+)'", m.group(2))
        if not anchor_match:
            continue
        anchor = anchor_match.group(1)
        wanted = anchor in WBC_ANCHORS or any(
            anchor.startswith(p) and anchor != p for p in WBC_ANCHORS
        )
        # Anchor 70 is emitted three times by the site; keep all of them so the
        # parser test can prove the duplicates do not create duplicate styles.
        if not wanted:
            continue
        if anchor in seen and not anchor.startswith("70"):
            continue
        seen.add(anchor)
        end = heads[i + 1].start() if i + 1 < len(heads) else len(html)
        tail = html[m.end():end]
        desc = re.search(r"<div class='beer-style-descriptors'>.*?</div>", tail, re.S)
        body.append(m.group(0))
        if desc:
            body.append(desc.group(0))

    missing = [a for a in WBC_ANCHORS if a not in seen]
    if missing:
        raise SystemExit(f"WBC anchors not found on the page: {missing}")

    return (
        "<!-- Trimmed excerpt of https://www.worldbeercup.org/compete/beer-styles/\n"
        "     Kept only for the parser tests. Rebuild with rebuild_style_fixtures.py. -->\n"
        "<div class='beer-style-toc'>\n" + "\n".join(toc) + "\n</div>\n"
        "<div class=\"beer-descriptions\">\n" + "\n".join(body) + "\n</div>\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    ba_out = FIXTURES / "ba_styles_2026.html"
    wbc_out = FIXTURES / "wbc_styles_2026.html"
    ba_out.write_text(build_ba(Path(argv[1])), encoding="utf-8")
    wbc_out.write_text(build_wbc(Path(argv[2])), encoding="utf-8")
    print(f"wrote {ba_out} ({ba_out.stat().st_size} bytes)")
    print(f"wrote {wbc_out} ({wbc_out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
