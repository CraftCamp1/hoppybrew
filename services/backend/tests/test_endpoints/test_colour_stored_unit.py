"""Every writer of a malt colour stores it on one scale: SRM (#427).

``modules/colour.py`` declares ``recipe_fermentables.color`` to be SRM, and
recipe metrics, scaling, as-brewed and mash pH convert from that unit before
Morey's equation. A writer that stores another scale in the column makes all
of them wrong without any of them noticing, so the writers are held to it:

* BeerXML's fermentable ``COLOR`` is degrees Lovibond (SRM for a liquid
  extract). It used to be stored as it came, so a Crystal 60 (60 degL, 80.5
  SRM) was read back as 60 SRM, 44.9 degL -- a quarter too pale -- and the
  export wrote the SRM back out as Lovibond.
* Brewfather's library ``color`` is SRM. It used to be written into the
  library's EBC columns, and divided by 1.97 again for the SRM ones.
"""

import io
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from Database.Models import LibraryFermentable, RecipeFermentable
from modules import colour
from modules.brewfather_importer import import_library_fermentable

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "beerxml_required_only.xml"

# A 20 L recipe: Maris Otter (from the fixture), a Crystal 60 and a liquid
# extract, the one fermentable BeerXML gives in SRM.
EXTRA = (
    b"</FERMENTABLE>\n"
    b"      <FERMENTABLE><NAME>Crystal 60</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE>"
    b"<AMOUNT>0.3</AMOUNT><YIELD>72.0</YIELD><COLOR>60.0</COLOR></FERMENTABLE>\n"
    b"      <FERMENTABLE><NAME>Light LME</NAME><VERSION>1</VERSION><TYPE>Extract</TYPE>"
    b"<AMOUNT>1.0</AMOUNT><YIELD>78.0</YIELD><COLOR>8.0</COLOR></FERMENTABLE>\n"
    b"    </FERMENTABLES>"
)


@pytest.fixture
def imported(client, db_session):
    xml = FIXTURE.read_bytes().replace(b"</FERMENTABLE>\n    </FERMENTABLES>", EXTRA)
    files = {"file": ("colour.xml", io.BytesIO(xml), "application/xml")}
    response = client.post("/recipes/import/beerxml", files=files)
    assert response.status_code == 200, response.text
    recipe_id = response.json()["recipe_ids"][0]
    rows = {
        row.name: row
        for row in db_session.query(RecipeFermentable).filter_by(recipe_id=recipe_id)
    }
    return recipe_id, rows


def test_beerxml_lovibond_is_stored_as_srm(imported):
    _, rows = imported
    # 60 degL is 1.3546 * 60 - 0.76 = 80.5 SRM. The column is an integer, so
    # the database may round it; either way it is not 60.
    assert float(rows["Crystal 60"].color) == pytest.approx(colour.lovibond_to_srm(60), abs=0.5)


def test_a_beerxml_liquid_extract_is_already_srm(imported):
    _, rows = imported
    assert float(rows["Light LME"].color) == pytest.approx(8.0, abs=0.5)


def test_beerxml_colour_reaches_morey_as_the_lovibond_it_was(imported):
    """What the recipe's colour is built from is the file's own Lovibond."""
    _, rows = imported
    grist = [(float(row.amount), float(row.color)) for row in rows.values()]
    stored = colour.grist_colour_srm(grist, 20.0)
    maris = rows["Maris Otter"]
    expected = colour.grist_colour_srm(
        [
            (float(maris.amount), colour.to_lovibond(float(maris.color), "srm")),
            (0.3, 60.0),
            (1.0, colour.srm_to_lovibond(8.0)),
        ],
        20.0,
        unit="lovibond",
    )
    # Integer rounding of the stored SRM moves this by well under 0.1 SRM.
    assert stored == pytest.approx(expected, abs=0.1)


def test_beerxml_export_writes_lovibond_back(client, imported):
    recipe_id, _ = imported
    response = client.get(f"/recipes/{recipe_id}/export/beerxml")
    assert response.status_code == 200, response.text
    root = ET.fromstring(response.content)
    colours = {
        ferm.findtext("NAME"): float(ferm.findtext("COLOR"))
        for ferm in root.iter("FERMENTABLE")
    }
    # Back on the scale the file used: within the column's integer rounding.
    assert colours["Crystal 60"] == pytest.approx(60.0, abs=0.5)
    assert colours["Light LME"] == pytest.approx(8.0, abs=0.5)


def test_brewfather_library_colour_lands_in_the_right_columns(db_session):
    # Brewfather's own record for a 200 EBC caramel malt.
    row = import_library_fermentable(
        db_session,
        {"name": "Caramel 200", "color": 101.52, "lovibond": 75.5},
        {},
    )
    assert isinstance(row, LibraryFermentable)
    assert row.color_srm_min == row.color_srm_max == 101.52
    assert row.color_ebc_min == row.color_ebc_max == pytest.approx(200.0, abs=0.01)
    assert row.color_lovibond == 75.5
    db_session.rollback()


def test_brewfather_library_without_a_colour_has_none(db_session):
    row = import_library_fermentable(db_session, {"name": "Rice hulls"}, {})
    assert row.color_ebc_min is None
    assert row.color_srm_min is None
    db_session.rollback()
