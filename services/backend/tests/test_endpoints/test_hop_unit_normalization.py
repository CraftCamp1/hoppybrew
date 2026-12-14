"""Canonical hop unit (grams) normalization on BeerXML import/export (#113)."""

import io
import re

from api.endpoints.recipes import _beerxml_hop_kg_to_grams
from modules.beerxml_exporter import _hop_grams_to_kg

# Minimal importable BeerXML; hop AMOUNT is 0.0283 kg (≈ 1 oz ≈ 28.3 g).
SAMPLE = b"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES>
<RECIPE>
 <NAME>Unit Test IPA</NAME>
 <VERSION>1</VERSION>
 <TYPE>All Grain</TYPE>
 <BREWER>Tester</BREWER>
 <BATCH_SIZE>20.0</BATCH_SIZE>
 <BOIL_SIZE>25.0</BOIL_SIZE>
 <BOIL_TIME>60</BOIL_TIME>
 <EFFICIENCY>75.0</EFFICIENCY>
 <HOPS>
  <HOP>
   <NAME>Citra</NAME>
   <VERSION>1</VERSION>
   <ALPHA>12.0</ALPHA>
   <AMOUNT>0.0283</AMOUNT>
   <USE>Boil</USE>
   <TIME>60.0</TIME>
   <FORM>Pellet</FORM>
  </HOP>
 </HOPS>
 <OG>1.055</OG>
 <FG>1.012</FG>
</RECIPE>
</RECIPES>
"""


def test_conversion_helpers_roundtrip():
    grams = _beerxml_hop_kg_to_grams(0.0283)
    assert round(grams, 1) == 28.3
    assert round(_hop_grams_to_kg(grams), 4) == 0.0283
    assert _beerxml_hop_kg_to_grams(None) is None
    assert _hop_grams_to_kg(None) is None


def test_beerxml_import_normalizes_hops_to_grams(client):
    files = {"file": ("r.xml", io.BytesIO(SAMPLE), "application/xml")}
    resp = client.post("/recipes/import/beerxml", files=files)
    assert resp.status_code == 200, resp.text
    rid = resp.json()["recipe_ids"][0]

    recipe = client.get(f"/recipes/{rid}").json()
    assert len(recipe["hops"]) == 1
    # 0.0283 kg stored as ~28.3 g, not 0.0283.
    assert round(float(recipe["hops"][0]["amount"]), 1) == 28.3


def test_beerxml_export_converts_hops_back_to_kg(client):
    files = {"file": ("r.xml", io.BytesIO(SAMPLE), "application/xml")}
    rid = client.post("/recipes/import/beerxml", files=files).json()[
        "recipe_ids"
    ][0]

    xml = client.get(f"/recipes/{rid}/export/beerxml").content.decode()
    m = re.search(r"<HOP>.*?<AMOUNT>([\d.eE+-]+)</AMOUNT>", xml, re.S)
    assert m, "no hop AMOUNT in exported BeerXML"
    # Grams converted back to kg → round-trips to the original ~0.0283 kg.
    assert abs(float(m.group(1)) - 0.0283) < 1e-4
