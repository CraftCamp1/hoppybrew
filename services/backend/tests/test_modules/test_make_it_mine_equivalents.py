"""The table of equivalents, and which group a name is found in."""

import pytest

from modules.make_it_mine import equivalents as eq
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST

KINDS = (FERMENTABLE, HOP, YEAST, MISC)


def _keys(kind):
    return [group["key"] for group in eq.table()[eq._SECTIONS[kind]]]


@pytest.mark.parametrize("kind", KINDS)
def test_keys_are_unique_and_every_swap_leads_somewhere(kind):
    keys = _keys(kind)
    assert keys and len(set(keys)) == len(keys)
    for key in keys:
        for swap in eq.swaps(kind, key):
            assert swap["key"] in keys and swap["key"] != key, (key, swap)
            assert swap["fit"] in ("close", "makeshift"), (key, swap)
            assert 0 < swap["factor"] <= 5, (key, swap)
            if "with" in swap:
                assert swap["with"]["key"] in keys and 0 < swap["with"]["factor"] < 1


def test_every_malt_group_says_what_the_recalculation_needs():
    for group in eq.table()["fermentables"]:
        low, high = group["ebc"]
        assert 0 <= low <= high, group["key"]
        assert 0 < group["extract"] <= 100, group["key"]
        assert group["role"], group["key"]


@pytest.mark.parametrize(
    ("name", "key"),
    [
        # One malt in the languages of the shops.
        ("Slad Plzeňský 1kg", "pilsner"),
        ("Pilsner Malz", "pilsner"),
        ("Weyermann® cseh pilseni maláta (EBC: 3-5)", "pilsner"),
        ("Weizen Malz", "wheat-pale"),
        ("Weizenmalz dunkel", "wheat-dark"),
        ("Slad Bavorský 1kg", "munich-light"),
        ("Münchner Malz Typ II", "munich-dark"),
        # The number decides, Roman or not.
        ("Caramünch® Typ 1", "caramel-100"),
        ("CARAMÜNCH II®", "caramel-120"),
        ("Carafa III", "black"),
        ("Carafa Special III", "black-dehusked"),
        ("Slad Cara-Arom 1 kg", "cara-aroma"),
        ("Special B", "special-b"),
        # Sugars.
        ("Kandizovaný cukor hnedý 500 g", "candi-dark"),
        ("Candied syrup", "candi-syrup-dark"),
        # An extract is an extract, whatever malt it was made from.
        ("Spraymalt light 8 EBC 1 kg", "extract-dry"),
        ("Weyermann® Bavarian Pilsner maltextract 4 kg", "extract-liquid"),
    ],
)
def test_a_malt_is_found_by_its_name(name, key):
    match = eq.classify(FERMENTABLE, name)
    assert match and match.key == key and match.sure


def test_an_extract_of_a_special_malt_is_not_the_pale_one():
    match = eq.classify(FERMENTABLE, "Malt extract liquid Muntons amber 1.5 kg")
    assert (match.key, match.sure) == ("extract-liquid", False)


def test_the_maltster_decides_what_a_shared_name_means():
    aroma = {
        maker: eq.classify(FERMENTABLE, "Aroma", maker=maker)
        for maker in ("Castle Malting", "Weyermann")
    }
    cara = eq.classify(FERMENTABLE, "Caraaroma", maker="Weyermann")
    assert aroma["Castle Malting"].key != cara.key


def test_a_beer_kit_is_not_an_ingredient_and_a_cherry_ale_is_no_malt():
    assert eq.is_kit("Beerkit MUNTONS Premium Pils")
    assert eq.classify(FERMENTABLE, "Brewferm Cherry Ale 1,7 kg") is None


@pytest.mark.parametrize(
    ("name", "key"),
    [
        # Degrees Lovibond, as American recipes write them.
        ("Caramel 40L", "caramel-100"),
        ("Crystal 60 L", "caramel-150"),
        ("Caramel/Crystal Malt - 10L", "cara-light"),
        ("Caramel/Crystal Malt - 40L", "caramel-100"),
        ("Caramel/Crystal Malt -120L", "caramel-200"),
        ("Briess Caramel 40L", "caramel-100"),
        ("Munich Malt - 10L", "munich-light"),
        ("Black Malt 500L", "black"),
        # EBC, as European shops do.
        ("Caramel malt 100 EBC 500 g", "caramel-100"),
        ("Karamelový slad 150 EBC", "caramel-150"),
        # A pack of syrup is still a pack.
        ("Invert syrup 1 L", "syrup-light"),
        ("Maltose syrup 1.4L", "extract-liquid"),
    ],
)
def test_the_colour_of_a_malt_is_not_a_pack_size(name, key):
    found = eq.classify(FERMENTABLE, name)
    assert found and found.key == key
    assert found.sure


def test_a_caramel_malt_without_a_colour_is_not_guessed():
    assert eq.classify(FERMENTABLE, "Caramel malt") is None
    assert eq.classify(FERMENTABLE, "Caramel malt", ebc=100.0).key == "caramel-100"


def test_a_page_for_every_caramel_malt_offers_all_of_them():
    keys = [match.key for match in eq.classify_product(FERMENTABLE, "SLADY KARAMELOVÉ")]
    assert {"caramel-100", "caramel-200", "special-b"} <= set(keys)
    assert [m.key for m in eq.classify_product(FERMENTABLE, "Special B")] == ["special-b"]


@pytest.mark.parametrize(
    ("text", "ebc"),
    [
        ("Dingemans Maris Otter MD 4,0 EBC 25 kg", 4.0),
        ("Slad 5-7 EBC", 6.0),
        ("maláta (EBC: 5,5-8,5)", 7.0),
        ("Slad EBC10-15 0,5KG", 12.5),
        ("Slad 25 kg", None),
        (None, None),
    ],
)
def test_the_colour_in_a_name(text, ebc):
    assert eq.ebc_in(text) == ebc


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Chmeľ Žatecký červeňák - 100 g", "saaz"),
        ("Saazer Hopfen", "saaz"),
        # The longest name wins: Celeia is a daughter of Styrian Golding.
        ("Styrian Golding Celeia Hopfen", "celeia"),
    ],
)
def test_a_hop_is_found_by_its_longest_name(name, key):
    assert eq.classify(HOP, name).key == key


@pytest.mark.parametrize(
    ("name", "maker", "code", "key"),
    [
        ("Flüssighefe Wyeast #3787 Belgian High Gravity (Trappist)", None, None, "westmalle"),
        ("Leuven Pale Ale", "Wyeast Labs", "3538", "wy3538"),
        ("LALLEMAND Kvasnice Abbaye Belgian Ale BBE 01.2025", None, None, "lalbrew-abbaye"),
        ("Fermentis SafAle US-05 11,5g", None, None, "chico"),
        ("California Ale Yeast", "White Labs", "WLP001", "chico"),
    ],
)
def test_a_yeast_is_found_by_its_code_or_its_name(name, maker, code, key):
    assert eq.classify(YEAST, name, maker=maker, code=code).key == key


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", [None, "", "   ", "kg", "£$%"])
def test_nothing_is_found_in_nothing(kind, name):
    assert eq.classify(kind, name) is None


def test_an_unknown_kind_or_key_is_empty_not_an_error():
    assert eq.classify("equipment", "Pilsner malt") is None
    assert eq.group("equipment", "pilsner") is None
    assert eq.group(FERMENTABLE, None) is None
    assert eq.swaps(HOP, "no-such-hop") == []
