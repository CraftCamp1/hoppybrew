"""The one field mapping, and the one that reads an old row back (#438)."""

from types import SimpleNamespace

from Services.style_scrapers.legacy_rows import from_stored_row
from Services.style_scrapers.mapping import beer_style_fields
from Services.style_scrapers.models import ScrapedStyle, StyleRange


def _style(**kwargs) -> ScrapedStyle:
    base = dict(
        name="New Zealand-Style India Pale Ale",
        source_url="https://example.invalid/guidelines/#936",
        origin="Other Origin Ale Styles",
        category="Ale",
        color="Straw to gold",
        clarity="Chill haze is acceptable at low temperatures.",
        malt_aroma_flavor="Low to medium intensity malt attributes",
        hop_aroma_flavor="High to intense, floral and fruity",
        bitterness="Medium-high to very high",
        fermentation_characteristics="Fruity esters are low to high",
        body="Medium-low to medium with a dry finish",
        additional_notes="Diacetyl and DMS should not be present.",
    )
    base.update(kwargs)
    return ScrapedStyle(**base)


def test_every_field_lands_under_the_heading_it_belongs_to():
    fields = beer_style_fields(_style())

    assert fields["appearance"] == (
        "Color: Straw to gold\n"
        "Clarity: Chill haze is acceptable at low temperatures."
    )
    assert fields["aroma"] == (
        "Malt aroma and flavor: Low to medium intensity malt attributes\n"
        "Hop aroma and flavor: High to intense, floral and fruity"
    )
    assert fields["flavor"] == (
        "Bitterness: Medium-high to very high\n"
        "Fermentation character: Fruity esters are low to high"
    )
    assert fields["mouthfeel"] == "Medium-low to medium with a dry finish"
    assert fields["comments"] == "Diacetyl and DMS should not be present."
    assert fields["source_url"] == "https://example.invalid/guidelines/#936"
    assert fields["subcategory"] == "Ale"


def test_the_bitterness_and_fermentation_no_longer_go_where_they_used_to():
    """They used to land in comments and mouthfeel, under the wrong headings."""
    fields = beer_style_fields(_style())
    assert "Medium-high to very high" not in (fields["comments"] or "")
    assert "Fruity esters" not in (fields["mouthfeel"] or "")


def test_description_holds_the_whole_text_because_search_reads_it():
    """GET /beer-styles?search= looks in name, description and examples."""
    description = beer_style_fields(_style())["description"]
    for fragment in (
        "Origin: Other Origin Ale Styles",
        "Color: Straw to gold",
        "Clarity: Chill haze",
        "Malt aroma and flavor: Low to medium",
        "Hop aroma and flavor: High to intense",
        "Bitterness: Medium-high",
        "Fermentation character: Fruity esters",
        "Body: Medium-low to medium",
        "Additional notes: Diacetyl and DMS",
    ):
        assert fragment in description


def test_a_missing_field_leaves_its_section_shorter_not_empty():
    fields = beer_style_fields(_style(clarity=None))
    assert fields["appearance"] == "Color: Straw to gold"
    assert "Clarity" not in fields["description"]


def test_a_style_with_no_text_at_all_maps_to_nulls_not_empty_strings():
    fields = beer_style_fields(
        ScrapedStyle(name="Experimental Beer", source_url="https://example.invalid/#1")
    )
    for column in ("description", "aroma", "appearance", "flavor", "mouthfeel", "comments"):
        assert fields[column] is None


def test_cider_headings_join_the_aroma_and_flavor_sections():
    fields = beer_style_fields(
        _style(
            name="Tannic Cider",
            apple_aroma_flavor="Medium to high apple character",
            tannin="Medium to high",
        )
    )
    assert "Apple aroma and flavor: Medium to high apple character" in fields["aroma"]
    assert "Tannin: Medium to high" in fields["flavor"]


def test_numbers_keep_their_types_and_missing_ends():
    fields = beer_style_fields(
        _style(
            og=StyleRange(1.060, 1.070),
            ibu=StyleRange(7.5, 70),
            srm=StyleRange(40, None),
        )
    )
    assert (fields["og_min"], fields["og_max"]) == (1.060, 1.070)
    # ibu is a NUMERIC column since 0085 (#550): a half IBU is kept, not cut.
    assert (fields["ibu_min"], fields["ibu_max"]) == (7.5, 70)
    assert (fields["color_min_srm"], fields["color_max_srm"]) == (40, None)
    assert fields["fg_min"] is None


def test_subcategory_can_be_left_out_so_a_refresh_does_not_rewrite_it():
    assert "subcategory" not in beer_style_fields(_style(), with_subcategory=False)


# --------------------------------------------------------------------------
# Reading a row an older import wrote
# --------------------------------------------------------------------------


def _stored_row(**kwargs):
    """A World Beer Cup row as the PDF import left it."""
    base = dict(
        name="Classic India Pale Ale",
        style_code="112",
        description=(
            "Body: Medium-low to medium\n\n"
            "Notes: The use of water with high mineral content may result in a "
            "crisp, dry beer."
        ),
        aroma=(
            "Malt: Medium-low to medium intensity malt attributes are present "
            "in aroma and \ufb02avor\n"
            "Hop: High to very high, exhibiting \ufb02oral and piney attributes"
        ),
        appearance=None,
        flavor=None,
        mouthfeel="Fruity esters are low to high. Diacetyl should not be present.",
        comments="Medium-high to very high",
        overall_impression=None,
        og_min=None,
        og_max=None,
        fg_min=None,
        fg_max=None,
        abv_min=6.3,
        abv_max=7.5,
        ibu_min=50,
        ibu_max=70,
        color_min_srm=4,
        color_max_srm=12,
        color_min_ebc=8,
        color_max_ebc=24,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_an_old_row_is_read_back_into_the_right_fields():
    style = from_stored_row(_stored_row())

    assert style.body == "Medium-low to medium"
    assert style.additional_notes.startswith("The use of water")
    assert style.malt_aroma_flavor.startswith("Medium-low to medium intensity")
    assert style.hop_aroma_flavor.startswith("High to very high")
    # These two were in the wrong columns.
    assert style.bitterness == "Medium-high to very high"
    assert style.fermentation_characteristics.startswith("Fruity esters are low to high")
    assert (style.ibu.min, style.ibu.max) == (50, 70)


def test_reading_an_old_row_expands_its_ligatures():
    style = from_stored_row(_stored_row())
    assert "flavor" in style.malt_aroma_flavor
    assert "floral" in style.hop_aroma_flavor
    assert "\ufb02" not in style.malt_aroma_flavor + style.hop_aroma_flavor


def test_remapping_an_old_row_moves_its_text_under_the_right_headings():
    fields = beer_style_fields(from_stored_row(_stored_row()), with_subcategory=False)

    assert fields["mouthfeel"] == "Medium-low to medium"
    assert "Fruity esters" not in fields["mouthfeel"]
    assert fields["comments"].startswith("The use of water")
    assert fields["flavor"].startswith("Bitterness: Medium-high to very high")
    assert "Fermentation character: Fruity esters" in fields["flavor"]


def test_a_row_already_in_the_new_shape_reads_back_unchanged():
    """A second refresh must not take the new labels apart and reshuffle them."""
    first = beer_style_fields(from_stored_row(_stored_row()), with_subcategory=False)
    remapped = _stored_row(
        description=first["description"],
        aroma=first["aroma"],
        appearance=first["appearance"],
        flavor=first["flavor"],
        mouthfeel=first["mouthfeel"],
        comments=first["comments"],
    )
    second = beer_style_fields(from_stored_row(remapped), with_subcategory=False)
    assert second == first


def test_an_old_row_with_colour_in_its_appearance_keeps_it():
    row = _stored_row(
        description="Color: Straw to gold\n\nNotes: Something worth keeping.",
        appearance="Color: Straw to gold\nClarity: Chill haze is acceptable",
    )
    style = from_stored_row(row)
    assert style.color == "Straw to gold"
    assert style.clarity == "Chill haze is acceptable"


# --------------------------------------------------------------------------
# A row the PDF import damaged
# --------------------------------------------------------------------------


# Abridged from the live row "English Mild or Bitter" (World Beer Cup, code
# 86): the PDF import ran four sub-styles together, so the vital-statistics
# table and the whole of the next sub-style ended up inside its Notes - ending
# with the words "Additional notes:", which is a label the new mapping writes.
_DAMAGED_NOTES = (
    "Original Gravity (Plato) 1.033-1.038 (8.3-9.5 Plato) Apparent "
    "Extract/Final Gravity (Plato) 1.006-1.012 Alcohol by Weight (Volume) "
    "2.40%-3.30% Bitterness (IBU) 20-35 Color SRM (EBC) 5-12(10-24 EBC) "
    "d . Special Bitter or Best Bitter Color: Deep gold to deep copper "
    "Clarity: Chill haze is acceptable at low temperatures Perceived Malt "
    "Aroma & Flavor: Medium residual malt sweetness should be present "
    "Perceived Bitterness: Medium and not harsh Body: Medium Additional notes:"
)


def _damaged_row(**kwargs):
    base = dict(
        name="English Mild or Bitter",
        style_code="86",
        description=(
            "Color: Light amber to medium amber\n\n"
            "Body: Low to medium-low\n\n"
            f"Notes: {_DAMAGED_NOTES}"
        ),
        aroma=(
            "Malt: Malt flavor and aroma dominate the flavor profile\n"
            "Hop: Very low to low"
        ),
        mouthfeel=(
            "Diacetyl is usually absent in these beers but may be present at "
            "very low levels. Fruity esters are very low to medium-low."
        ),
        comments="Very low to low",
    )
    base.update(kwargs)
    return _stored_row(**base)


def test_a_run_together_row_does_not_put_the_statistics_table_on_the_page():
    """The table and the next entry are cut, not relabelled into Comments."""
    style = from_stored_row(_damaged_row())

    assert style.color == "Light amber to medium amber"
    assert style.body == "Low to medium-low"
    assert style.additional_notes is None
    for leak in ("Original Gravity", "Perceived Malt Aroma", "Special Bitter"):
        assert leak not in (style.additional_notes or "")


def test_a_run_together_row_keeps_its_own_bitterness_and_fermentation():
    """The words "Additional notes:" inside a value are not a label.

    Reading them as one made the row look already-refreshed, which sent the
    bitterness and the fermentation characteristics - the two fields the old
    import put in the wrong columns - to None instead of to their own
    headings.
    """
    style = from_stored_row(_damaged_row())

    assert style.bitterness == "Very low to low"
    assert style.fermentation_characteristics.startswith("Diacetyl is usually absent")

    fields = beer_style_fields(style, with_subcategory=False)
    assert fields["flavor"].startswith("Bitterness: Very low to low")
    assert "Fermentation character: Diacetyl" in fields["flavor"]
    assert "Original Gravity" not in fields["description"]


def test_a_damaged_row_still_reads_back_unchanged_the_second_time():
    first = beer_style_fields(from_stored_row(_damaged_row()), with_subcategory=False)
    remapped = _damaged_row(
        description=first["description"],
        aroma=first["aroma"],
        appearance=first["appearance"],
        flavor=first["flavor"],
        mouthfeel=first["mouthfeel"],
        comments=first["comments"],
    )
    assert beer_style_fields(from_stored_row(remapped), with_subcategory=False) == first


def test_a_styles_own_words_are_not_mistaken_for_the_statistics_table():
    """Several styles write "original gravity" in an ordinary sentence.

    Three live World Beer Cup rows do: cutting a style's prose at its own
    words would be a worse fault than the run-together entry this guards
    against.
    """
    row = _stored_row(
        description=(
            "Body: Medium\n\n"
            "Notes: Any beer in this category may be entered regardless of "
            "original gravity, and perceived bitterness is judged against the "
            "underlying style rather than in absolute terms."
        ),
    )
    style = from_stored_row(row)

    assert style.additional_notes.endswith("in absolute terms.")
    assert "original gravity" in style.additional_notes
    assert "perceived bitterness" in style.additional_notes
