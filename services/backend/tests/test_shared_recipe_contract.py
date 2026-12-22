"""The shared recipe format: this app and the recipes repository agree on it.

``tests/fixtures/shared_recipes/`` is a copy of files of the public repository
https://github.com/hoppybrew/recipes:

- ``recipe.schema.json``: its ``schema/recipe.schema.json``
- ``samples.json``: its ``tests/samples.json``, good and bad recipes
- ``recipes/``: five of its recipes, three beers and two ciders
- ``index.json``: what its build makes of those five

When the format changes there, copy the files again; what fails here is what
``modules/shared_recipe_format.py`` has to follow.
"""

import copy
import json
from pathlib import Path

import pytest

from modules import shared_recipe_format as fmt
from modules.shared_recipes import IndexEntry

FIXTURES = Path(__file__).parent / "fixtures" / "shared_recipes"
SCHEMA = json.loads((FIXTURES / "recipe.schema.json").read_text(encoding="utf-8"))
SAMPLES = json.loads((FIXTURES / "samples.json").read_text(encoding="utf-8"))
RECIPES = {
    path.stem: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted((FIXTURES / "recipes").glob("*.json"))
}
INDEX = json.loads((FIXTURES / "index.json").read_text(encoding="utf-8"))

# Rules both sides have in other words: this app checks the text with code, and
# keeps "a date" apart from "no digits past 31".
_WORDED_ELSEWHERE = {"pattern", "description", "title", "default", "format"}


def _flatten(node, defs):
    """A pydantic schema node as the repository writes it: no refs, no "or null"."""
    if "$ref" in node:
        node = {**defs[node["$ref"].split("/")[-1]], **{k: v for k, v in node.items() if k != "$ref"}}
    if "anyOf" in node:
        real = [option for option in node["anyOf"] if option.get("type") != "null"]
        assert len(real) == 1
        node = _flatten(real[0], defs)
    return {key: value for key, value in node.items() if key not in _WORDED_ELSEWHERE}


def _compare(ours, theirs, defs, path):
    ours = _flatten(ours, defs)
    theirs = {k: v for k, v in theirs.items() if k not in _WORDED_ELSEWHERE | {"$schema", "$id"}}
    if "enum" in theirs or "const" in theirs:
        said = ours.get("enum", [ours.get("const")])
        assert list(said) == list(theirs.get("enum", [theirs.get("const")])), path
        return
    assert ours["type"] == theirs["type"], path
    if theirs["type"] == "object":
        assert set(ours["properties"]) == set(theirs["properties"]), path
        assert set(ours.get("required", [])) == set(theirs.get("required", [])), path
        for key, value in theirs["properties"].items():
            _compare(ours["properties"][key], value, defs, f"{path}.{key}")
    elif theirs["type"] == "array":
        assert ours.get("minItems", 0) == theirs.get("minItems", 0), path
        assert ours["maxItems"] == theirs["maxItems"], path
        _compare(ours["items"], theirs["items"], defs, f"{path}[]")
    else:
        for limit in ("minimum", "maximum", "minLength", "maxLength"):
            # A date's length follows from its pattern; an empty address from its.
            if limit in theirs or (limit in ours and "date" not in path):
                assert ours.get(limit) == theirs.get(limit), f"{path} {limit}"


def test_the_models_say_what_the_schema_says():
    model = fmt.SharedRecipe.model_json_schema()
    _compare(model, SCHEMA, model["$defs"], "recipe")


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s["what"])
def test_the_samples(sample):
    """What the repository takes is read here, and what does not fit is refused.

    Two things are read here on purpose though the repository refuses them: an
    unknown key (a later version may add one) and an empty style.
    """
    document = {**copy.deepcopy(RECIPES[sample["base"]]), **sample["change"]}
    lenient = "unknown key" in sample["what"] or sample["what"] == "null"
    if sample["fits_schema"] or lenient:
        fmt.parse_document(document)
    else:
        with pytest.raises(fmt.InvalidSharedRecipe) as refused:
            fmt.parse_document(document)
        assert refused.value.problems


@pytest.mark.parametrize("slug", RECIPES)
def test_the_figures_are_what_this_app_works_out(slug):
    document = fmt.parse_document(RECIPES[slug])
    assert fmt.calculated_figures(document) == RECIPES[slug]["calculated"]


@pytest.mark.parametrize("entry", INDEX["recipes"], ids=lambda e: e["slug"])
def test_the_index_is_read(entry):
    read = IndexEntry.read(entry)
    recipe = RECIPES[entry["slug"]]
    assert (read.name, read.og, read.author) == (
        recipe["name"], recipe["calculated"]["og"], recipe["author"]
    )
    # Everything the build writes is a field here.
    assert set(entry) <= set(IndexEntry.model_fields)


def test_a_newer_format_says_so():
    with pytest.raises(fmt.InvalidSharedRecipe, match="newer format"):
        fmt.parse_document({**RECIPES["backyard-pale-ale"], "format_version": 2})


@pytest.mark.parametrize("name, slug", [
    ("Häxan's Pale Ale!", "haxans-pale-ale"),
    ("../../etc/passwd", "etc-passwd"),
    ("$(id)", "id-recipe"),
    ("黒ビール", "recipe"),
    ("x" * 90, "x" * 60),
])
def test_the_slug_of_a_name(name, slug):
    assert fmt.slugify(name) == slug
    assert fmt.SLUG_RE.fullmatch(slug)
