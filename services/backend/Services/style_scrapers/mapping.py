"""The one place that decides which column a scraped field lands in.

Before this existed, the Brewers Association and World Beer Cup fields were
mapped where they happened to fit: colour, clarity, body and the notes went
only into ``description`` (which the detail page shows *only* when every other
section is empty, so they never appeared), fermentation characteristics landed
under "Mouthfeel" and the bitterness under "Comments".

What goes where now, for the sources that describe a style in the BA's
vocabulary (BA, WBC):

    appearance  Color, Clarity
    aroma       Perceived Malt Aroma & Flavor, Perceived Hop Aroma & Flavor
                (and Perceived Apple Aroma & Flavor for cider)
    flavor      Perceived Bitterness, Fermentation Characteristics
                (and Perceived Tannin for cider)
    mouthfeel   Body
    comments    Additional notes
    description every one of the above, labelled, as one block of text

``description`` holds the lot because ``GET /beer-styles?search=`` looks in
``name``, ``description`` and ``examples`` - it is the search text, and the
page only renders it when no other section has anything.
"""

from __future__ import annotations

from typing import Optional

from .models import ScrapedStyle

# The labels the stored text carries. Changing one rewrites every row on the
# next refresh, so they are here rather than inline.
LABEL_COLOR = "Color"
LABEL_CLARITY = "Clarity"
LABEL_MALT = "Malt aroma and flavor"
LABEL_HOP = "Hop aroma and flavor"
LABEL_APPLE = "Apple aroma and flavor"
LABEL_BITTERNESS = "Bitterness"
LABEL_TANNIN = "Tannin"
LABEL_FERMENTATION = "Fermentation character"
LABEL_BODY = "Body"
LABEL_NOTES = "Additional notes"
LABEL_ORIGIN = "Origin"
LABEL_OVERALL = "Overall impression"

# Columns an import or a refresh may write. Anything else on the row (the
# fact-check fields, is_custom, created_at, category_id, and the id itself) is
# none of their business. The scrapers set a subset: the four BJCP-only
# sections at the end are only ever written by an import that carries them,
# which is why a refresh cannot clear them.
SCRAPED_COLUMNS = (
    "style_code",
    "subcategory",
    "abv_min",
    "abv_max",
    "og_min",
    "og_max",
    "fg_min",
    "fg_max",
    "ibu_min",
    "ibu_max",
    "color_min_srm",
    "color_max_srm",
    "color_min_ebc",
    "color_max_ebc",
    "description",
    "aroma",
    "appearance",
    "flavor",
    "mouthfeel",
    "overall_impression",
    "comments",
    "source_url",
    "history",
    "ingredients",
    "comparison",
    "examples",
)


def _labelled(*pairs: tuple[str, Optional[str]], separator: str = "\n") -> Optional[str]:
    parts = [f"{label}: {value}" for label, value in pairs if value]
    return separator.join(parts) if parts else None


def appearance_text(style: ScrapedStyle) -> Optional[str]:
    return _labelled((LABEL_COLOR, style.color), (LABEL_CLARITY, style.clarity))


def aroma_text(style: ScrapedStyle) -> Optional[str]:
    return _labelled(
        (LABEL_MALT, style.malt_aroma_flavor),
        (LABEL_HOP, style.hop_aroma_flavor),
        (LABEL_APPLE, style.apple_aroma_flavor),
    )


def flavor_text(style: ScrapedStyle) -> Optional[str]:
    return _labelled(
        (LABEL_BITTERNESS, style.bitterness),
        (LABEL_TANNIN, style.tannin),
        (LABEL_FERMENTATION, style.fermentation_characteristics),
    )


def description_text(style: ScrapedStyle) -> Optional[str]:
    """Everything the source said, in one searchable block.

    The origin heading rides along here: it is worth searching for ("British
    Origin Ale Styles") but there is nowhere on the page to show it yet.
    """
    return _labelled(
        (LABEL_ORIGIN, style.origin),
        (LABEL_OVERALL, style.overall_impression),
        (LABEL_COLOR, style.color),
        (LABEL_CLARITY, style.clarity),
        (LABEL_MALT, style.malt_aroma_flavor),
        (LABEL_HOP, style.hop_aroma_flavor),
        (LABEL_APPLE, style.apple_aroma_flavor),
        (LABEL_BITTERNESS, style.bitterness),
        (LABEL_TANNIN, style.tannin),
        (LABEL_FERMENTATION, style.fermentation_characteristics),
        (LABEL_BODY, style.body),
        (LABEL_NOTES, style.additional_notes),
        separator="\n\n",
    )


def beer_style_fields(style: ScrapedStyle, *, with_subcategory: bool = True) -> dict:
    """The ``beer_styles`` column values for one scraped style.

    ``with_subcategory`` is off for the World Beer Cup refresh: those rows
    already carry the category wording the Beer Styles page's filter shows
    ("Ale Styles"), and the page spells it differently ("Ale Style"), so
    rewriting it would split one filter entry into two for no gain.
    """
    fields = {
        "style_code": style.style_code,
        "abv_min": style.abv.min,
        "abv_max": style.abv.max,
        "og_min": style.og.min,
        "og_max": style.og.max,
        "fg_min": style.fg.min,
        "fg_max": style.fg.max,
        # Not cut to a whole number any more: the column is NUMERIC since
        # 0085_style_ibu_numeric (#550), and int() turned 7.5 into 7.
        "ibu_min": style.ibu.min,
        "ibu_max": style.ibu.max,
        "color_min_srm": style.srm.min,
        "color_max_srm": style.srm.max,
        "color_min_ebc": style.ebc.min,
        "color_max_ebc": style.ebc.max,
        "description": description_text(style),
        "aroma": aroma_text(style),
        "appearance": appearance_text(style),
        "flavor": flavor_text(style),
        "mouthfeel": style.body,
        "overall_impression": style.overall_impression,
        "comments": style.additional_notes,
        "source_url": style.source_url,
    }
    if with_subcategory:
        fields["subcategory"] = style.category
    return fields
