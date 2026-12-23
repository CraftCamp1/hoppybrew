"""From a model's answer to suggestions (``modules/ai_chat/photo_reading.py``)."""

import json

import pytest

from modules.ai_chat import photo_reading
from modules.ai_chat.errors import AIError


def one(**drink):
    drinks = photo_reading.parse(json.dumps({"photo": "drinks", "drinks": [drink]}))["drinks"]
    return drinks[0]["fields"] if drinks else None


@pytest.mark.parametrize("printed, read", [
    ("4.9", 4.9), ("5,6 % vol", 5.6), ("alc. 0.0%", 0), (5, 5), (4.75, 4.75), ("10% ABV", 10),
    ("12°", None), ("11 °P", None), ("Plato 12", None), ("5-6 %", None), ("0,5 l", None), ("500ml", None),
    ("strong", None), ("", None), (None, None), (True, None), ("1842", None), (-1, None),
    (float("nan"), None), (float("inf"), None), ({"value": 5}, None), ("9" * 400, None),
])
def test_a_strength_only_when_it_is_one(printed, read):
    fields = one(name="Pils", abv=printed)
    assert fields.get("abv") == read
    assert fields["drink_name"] == "Pils"


@pytest.mark.parametrize("field, value", [
    ("name", "x" * 201), ("name", ["a", 1, {}]), ("type", "wine"), ("ibu", "2000"), ("style", 7),
    ("hops", "x" * 501), ("brewery", "\x00\u200b"),
])
def test_what_does_not_fit_is_left_out_and_the_rest_stays(field, value):
    fields = one(**{"name": "Pils", "brewery": "B", "abv": "5", field: value})
    kept = {"name": "drink_name", "type": "beverage_type"}.get(field, field)
    if value == ["a", 1, {}]:
        assert fields[kept] == "a"
    else:
        assert kept not in fields
    assert fields["abv"] == 5


def test_hops_may_come_as_a_list_and_the_type_in_capitals():
    assert one(name="IPA", hops=["Citra", "Mosaic"], type="Beer") == {
        "drink_name": "IPA", "hops": "Citra, Mosaic", "beverage_type": "beer"}


def test_the_back_of_a_bottle_has_no_name():
    assert one(name="", abv="5", type="beer") == {"abv": 5, "beverage_type": "beer"}
    assert one(name="", type="beer") is None


def test_a_fence_and_a_sentence_around_it():
    text = 'Here you are:\n```json\n{"photo": "drinks", "drinks": [{"name": "Pils"}]}\n```\nCheers!'
    assert photo_reading.parse(text)["drinks"][0]["fields"] == {"drink_name": "Pils"}


def test_a_list_leaves_out_doubles_and_what_has_no_name():
    reading = photo_reading.parse(json.dumps({"drinks": [
        {"name": "A", "abv": "5"}, {"name": "A", "abv": "5"}, {"abv": "6"}, {"name": "A", "abv": "9"},
        "B", None, {"name": "C"},
    ]}))
    assert [d["fields"]["drink_name"] for d in reading["drinks"]] == ["A", "A", "C"]
    assert reading["more"] is False


def test_the_words_on_a_label_are_short_and_few():
    words = ["citrus", "CITRUS", "", 4, "x" * 41, *(f"word {n}" for n in range(20))]
    reading = photo_reading.parse(json.dumps({"drinks": [{"flavour_words": words}]}))
    says = reading["drinks"][0]["label_says"]
    assert says[:2] == ["citrus", "word 0"] and len(says) == photo_reading.MAX_FLAVOUR_WORDS


def test_thousands_of_rows_are_not_all_looked_at():
    rows = [{"name": f"N{n}"} for n in range(5000)]
    reading = photo_reading.parse(json.dumps({"drinks": rows}))
    assert len(reading["drinks"]) == photo_reading.MAX_DRINKS and reading["more"] is True


def test_no_photo_seen_is_a_model_that_cannot_see():
    with pytest.raises(AIError) as caught:
        photo_reading.parse('{"photo": "no_photo", "drinks": []}')
    assert caught.value.code == "no_vision"


def test_the_schema_is_one_both_providers_enforce():
    """Every object closed, with every key required; no bounds, which they refuse."""
    def check(node):
        if node["type"] == "object":
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])
            for child in node["properties"].values():
                check(child)
        elif node["type"] == "array":
            assert set(node) == {"type", "items"}
            check(node["items"])
        else:
            assert set(node) <= {"type", "enum"}

    check(photo_reading.SCHEMA)
    # The example in the instructions is an answer to it.
    line = next(row for row in photo_reading.SYSTEM.splitlines() if row.startswith("{"))
    example = json.loads(line)
    assert set(example) == set(photo_reading.SCHEMA["properties"])
    assert set(example["drinks"][0]) == set(photo_reading.SCHEMA["properties"]["drinks"]["items"]["properties"])
    assert f"at most {photo_reading.MAX_DRINKS}" in photo_reading.SYSTEM
