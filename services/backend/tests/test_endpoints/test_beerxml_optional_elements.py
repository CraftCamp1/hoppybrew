"""A BeerXML file that leaves out optional elements imports in full (#499).

#499 was a ``<FERMENTABLE>`` without ``<NOTES>`` breaking the import page's
preview. That was the frontend's parser; the backend reads every element with
``_get_text``/``_get_float``, which answer ``None`` for a missing one. These
tests hold the backend to that for every record type, with a real BeerXML 1.0
recipe carrying only the required elements
(``tests/fixtures/beerxml_required_only.xml``, also read by the frontend's
``test/components/beerxmlPreview.spec.ts``).
"""

import io
from pathlib import Path

import pytest

from modules.beerxml_parser import parse_beerxml, validate_beerxml

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "beerxml_required_only.xml"


@pytest.fixture
def required_only() -> bytes:
    return FIXTURE.read_bytes()


def test_the_fixture_is_valid_beerxml(required_only):
    result = validate_beerxml(required_only)
    assert result["valid"] is True
    assert result["recipe_count"] == 1
    assert result["errors"] == []
    assert result["warnings"] == []


def test_parser_reads_every_record_and_leaves_optional_fields_none(required_only):
    [recipe] = parse_beerxml(required_only)

    assert recipe.name == "Required Only Bitter"
    assert recipe.notes is None

    [fermentable] = recipe.fermentables
    assert fermentable.name == "Maris Otter"
    assert fermentable.amount == 3.2
    for field in ("notes", "origin", "supplier", "moisture", "protein", "recommend_mash"):
        assert getattr(fermentable, field) is None, field
    assert fermentable.add_after_boil is False

    [hop] = recipe.hops
    assert hop.name == "East Kent Goldings"
    for field in ("notes", "form", "type", "origin", "beta", "hsi"):
        assert getattr(hop, field) is None, field

    [yeast] = recipe.yeasts
    assert yeast.name == "London Ale"
    for field in ("notes", "laboratory", "product_id", "attenuation", "flocculation"):
        assert getattr(yeast, field) is None, field

    [misc] = recipe.miscs
    assert misc.name == "Protafloc"
    for field in ("notes", "use_for", "display_amount"):
        assert getattr(misc, field) is None, field
    assert misc.amount_is_weight is False


def test_import_endpoint_imports_the_required_only_recipe(client, required_only):
    files = {"file": ("required-only.xml", io.BytesIO(required_only), "application/xml")}

    response = client.post("/recipes/import/beerxml", files=files)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["imported_count"] == 1
    assert body["skipped_count"] == 0
    assert body["errors"] == []

    recipe = client.get(f"/recipes/{body['recipe_ids'][0]}").json()
    assert recipe["name"] == "Required Only Bitter"
    assert [f["name"] for f in recipe["fermentables"]] == ["Maris Otter"]
    assert recipe["fermentables"][0]["notes"] is None
    assert [h["name"] for h in recipe["hops"]] == ["East Kent Goldings"]
    assert [y["name"] for y in recipe["yeasts"]] == ["London Ale"]
    assert [m["name"] for m in recipe["miscs"]] == ["Protafloc"]


def test_import_endpoint_takes_a_fermentable_without_notes_beside_one_with(client, required_only):
    """The issue's own case: NOTES on one fermentable and not on the next."""
    xml = required_only.replace(
        b"</FERMENTABLE>\n    </FERMENTABLES>",
        b"</FERMENTABLE>\n"
        b"      <FERMENTABLE><NAME>Crystal 60</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE>"
        b"<AMOUNT>0.2</AMOUNT><YIELD>72.0</YIELD><COLOR>60.0</COLOR>"
        b"<NOTES>Toffee</NOTES></FERMENTABLE>\n"
        b"    </FERMENTABLES>",
    )
    assert xml != required_only
    files = {"file": ("mixed.xml", io.BytesIO(xml), "application/xml")}

    response = client.post("/recipes/import/beerxml", files=files)

    assert response.status_code == 200, response.text
    recipe = client.get(f"/recipes/{response.json()['recipe_ids'][0]}").json()
    notes = {f["name"]: f["notes"] for f in recipe["fermentables"]}
    assert notes == {"Maris Otter": None, "Crystal 60": "Toffee"}
