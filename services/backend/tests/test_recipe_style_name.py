"""Tests for Recipes.style_name (surfaced on batch cards, #98 follow-up)."""

from Database.Models.recipes import Recipes
from Database.Models.beer_styles import BeerStyle


def test_style_name_reads_related_style():
    recipe = Recipes(name="My Pils")
    recipe.style = BeerStyle(name="Czech Pale Lager")  # in-memory relationship
    assert recipe.style_name == "Czech Pale Lager"


def test_style_name_none_without_style():
    recipe = Recipes(name="Styleless")
    assert recipe.style_name is None
