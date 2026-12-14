from pydantic import ConfigDict
from typing import Optional
from Database.Schemas.strict_input import WriteModel

STYLE_GUIDELINE_EXAMPLE = {
    "block_heading": "21A - American IPA",
    "circle_image": "https://cdn.hoppybrew.io/styles/american-ipa.png",
    "category": "IPA",
    "color": "Gold to amber",
    "clarity": "Generally clear with possible hop haze.",
    "perceived_malt_and_aroma": "Low to medium maltiness supporting hop aroma.",
    "perceived_hop_and_aroma": "Citrus, fruit, and pine hop character dominates.",
    "perceived_bitterness": "Assertive but clean bitterness.",
    "fermentation_characteristics": "Clean fermentation profile with minimal esters.",
    "body": "Medium-light to medium body.",
    "additional_notes": "Dry hopping is common and expected.",
    "og": "1.056 - 1.070",
    "fg": "1.008 - 1.014",
    "abv": "5.5% - 7.5%",
    "ibu": "40 - 70",
    "ebc": "8 - 20",
}


class StyleGuidelineBase(WriteModel):
    block_heading: str
    # Nullable in the table, and the scraper only fills it when the origin
    # heading carries an image (#440).
    circle_image: Optional[str] = None
    category: str
    color: Optional[str] = None
    clarity: Optional[str] = None
    perceived_malt_and_aroma: Optional[str] = None
    perceived_hop_and_aroma: Optional[str] = None
    perceived_bitterness: Optional[str] = None
    fermentation_characteristics: Optional[str] = None
    body: Optional[str] = None
    additional_notes: Optional[str] = None
    og: Optional[str] = None
    fg: Optional[str] = None
    abv: Optional[str] = None
    ibu: Optional[str] = None
    ebc: Optional[str] = None

    model_config = ConfigDict(
        from_attributes=True, json_schema_extra={"example": STYLE_GUIDELINE_EXAMPLE}
    )


class StyleGuidelineBaseCreate(StyleGuidelineBase):
    model_config = ConfigDict(
        from_attributes=True, json_schema_extra={"example": STYLE_GUIDELINE_EXAMPLE}
    )


class StyleGuideline(StyleGuidelineBase):
    """StyleGuideline schema with ID for responses"""

    id: Optional[int] = None
    # Every column of ``style_guidelines`` is nullable, and rows are written by
    # the scraper as well as through this API. A create still has to name its
    # heading and category, but a stored row that lacks one must stay readable:
    # one such row used to turn the whole list into a 500 (#440).
    block_heading: Optional[str] = None
    category: Optional[str] = None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**STYLE_GUIDELINE_EXAMPLE, "id": 1}},
    )
