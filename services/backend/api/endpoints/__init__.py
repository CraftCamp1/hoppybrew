# Inventory create/update handlers were merged into their base modules
# (hops/fermentables/miscs/yeasts) so routes no longer register via import
# side effects; every router is included explicitly in api/router.py (#234).
from . import recipes
from . import batches
from . import hops
from . import fermentables
from . import style_guidelines
from . import logs
from . import questions

# Profile endpoints

from . import water_profiles
from . import mash_profiles
from . import equipment_profiles
from . import fermentation_profiles
from . import fermentation_readings
from . import miscs
from . import users
from . import yeasts
from . import trigger_beer_styles_processing
from . import health
from . import references
from . import homeassistant
from . import calculators
from . import stock_ledger
from . import recipe_attachments

__all__ = [
    "recipes",
    "batches",
    "hops",
    "fermentables",
    "style_guidelines",
    "logs",
    "questions",
    "water_profiles",
    "mash_profiles",
    "equipment_profiles",
    "fermentation_profiles",
    "fermentation_readings",
    "miscs",
    "users",
    "yeasts",
    "trigger_beer_styles_processing",
    "health",
    "references",
    "homeassistant",
    "calculators",
    "stock_ledger",
    "recipe_attachments",
]
