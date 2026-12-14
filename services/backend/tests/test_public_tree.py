"""The public tree ships no third-party data and no owner-only ops material.

Release phase 2 (rows 4, 5, 8, 30, 34, 35, 42 of the personal-vs-public
table) moved the preview stack and its walkthroughs, the dated status logs,
the deploy runbook and the one-off live repairs to the owner's private add-on,
and removed the scraped third-party data, the BeerSmith sample files and the
committed PlantUML jar. These tests keep them from coming back by accident.

They read the repository checkout, so they skip where only
``services/backend`` is present (the image).
"""

import re
from pathlib import Path

import pytest
from defusedxml import ElementTree

from modules.beerxml_parser import parse_beerxml, validate_beerxml

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"

pytestmark = pytest.mark.skipif(
    not (ROOT / "README.md").is_file() or not (ROOT / "services").is_dir(),
    reason="repository root not in this checkout",
)


@pytest.mark.parametrize(
    "relative",
    [
        "data/scraped",
        "docker-compose.preview.yml",
        ".env.preview.example",
        "tools/access_edge_stub.py",
        "documents/status",
        "documents/guides/DEPLOY_AND_ROLLBACK.md",
        "documents/archive",
        "documents/docs",
        "notebooks",
        "calc.ipynb",
    ],
)
def test_moved_or_removed_material_is_not_back(relative):
    assert not (ROOT / relative).exists(), f"{relative} belongs in the private add-on or nowhere"


def test_no_preview_walkthroughs_in_scripts():
    assert sorted(p.name for p in (ROOT / "scripts").glob("preview-*")) == []


#: Still public on purpose: ``0092_colour_source`` and ``modules/colour.py``
#: name it as the one writer of the repair colour sources (#558), and it had
#: not been run on the original install when the others moved.
STILL_PUBLIC = {"repair_colour_scale.py"}


def test_no_one_off_live_repairs_in_the_backend_tools():
    tools = ROOT / "services" / "backend" / "tools"
    leftovers = sorted(
        p.name
        for pattern in ("backfill_*.py", "repair_*.py", "sync_fermentation_notes.py", "list_unscaled_batches.py")
        for p in tools.glob(pattern)
        if p.name not in STILL_PUBLIC
    )
    assert leftovers == []


def test_no_jar_is_committed_and_plantuml_is_pinned_by_checksum():
    assert sorted(p.name for p in (ROOT / "tools").glob("*.jar")) == []
    wrapper = (ROOT / "tools" / "plantuml").read_text(encoding="utf-8")
    assert re.search(r'^PLANTUML_VERSION="\d+\.\d+\.\d+"$', wrapper, re.M)
    assert re.search(r'^PLANTUML_SHA256="[0-9a-f]{64}"$', wrapper, re.M)


# --------------------------------------------------------------------------- #
# The BeerXML samples in data/ are our own
# --------------------------------------------------------------------------- #

SAMPLES = ("recipes.xml", "hops.xml", "fermentables.xml")


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_files_are_self_written(name):
    text = (DATA / name).read_text(encoding="utf-8")
    for marker in ("Brad Smith", "BeerSmith"):
        assert marker not in text, f"{name} still carries third-party sample content"


def test_sample_recipes_are_valid_beerxml_and_parse_in_full():
    content = (DATA / "recipes.xml").read_bytes()

    result = validate_beerxml(content)
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["recipe_count"] >= 2

    recipes = parse_beerxml(content)
    assert len(recipes) == result["recipe_count"]
    for recipe in recipes:
        assert recipe.name
        assert recipe.batch_size and recipe.batch_size > 0
        assert recipe.fermentables, recipe.name
        assert recipe.hops, recipe.name
        assert recipe.yeasts, recipe.name


@pytest.mark.parametrize(
    "name, root, record",
    [("hops.xml", "HOPS", "HOP"), ("fermentables.xml", "FERMENTABLES", "FERMENTABLE")],
)
def test_sample_ingredient_lists_are_beerxml_record_sets(name, root, record):
    tree = ElementTree.parse(DATA / name)
    assert tree.getroot().tag == root
    records = tree.getroot().findall(record)
    assert len(records) >= 3
    for element in records:
        assert element.findtext("NAME")
        assert element.findtext("VERSION") == "1"
