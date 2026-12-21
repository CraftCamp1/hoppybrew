"""The starter ingredient library a brand-new HoppyBrew database begins with.

This data was written for HoppyBrew from typical, publicly known brewing
figures. It is not copied from any maltster's, hop merchant's or yeast lab's
catalogue, nor from another brewing program's database or any website.
**It may be reused freely**, for any purpose and without attribution.

What it is: a small, generic library, so a new install has something to pick
from before its brewer adds their own. Generic names only (no trademarks, no
vendor product codes): "Dextrin malt", not a brand; "Clean American ale", not
a lab's strain number. Proprietary hop varieties are left out; brewers add the
ones they use.

Who reads it: ``seeds/starter_library.py``, which migration
``0095_starter_library`` calls once, on a database that is brand new (see that
module for exactly what "brand new" means), and ``python -m seeds
starter_library``, which adds whatever is missing on an existing install.
Changing a value here changes what the *next* fresh install gets; databases
that already have the library keep their rows.

Units, as the library tables store them:

* fermentable colour in **EBC** (``color_ebc_min``/``_max``); the seeder writes
  the SRM (EBC / 1.97) and the degrees Lovibond beside it through
  ``modules.colour``, the way the Brewfather importer has done since #557;
* fermentable ``yield_percent`` is the extract yield in percent (fine grind,
  as is); the seeder derives ``potential`` (specific gravity of 1 lb in 1 US
  gallon) as ``1 + yield / 100 x 0.046``, sucrose being 46 ppg at 100 %;
* hop alpha and beta acids in percent of the cone's weight;
* yeast attenuation in percent (apparent), temperatures in **degrees C**,
  alcohol tolerance in % ABV;
* misc amounts for a batch of about 20 L, and per litre.
"""

from __future__ import annotations

from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# Fermentables
# ---------------------------------------------------------------------------
# ``type`` follows the BeerXML / Brewfather words the app already reads
# (``modules.brew_losses.KETTLE_TYPES``): Grain, Adjunct, Sugar, Extract,
# Dry Extract; and Juice, for cider. ``max_in_batch_percent`` is a usual upper
# limit in the grist.

FERMENTABLES: List[Dict[str, Any]] = [
    # Base malts
    {
        "name": "Pilsner malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (3, 4),
        "yield_percent": 81,
        "max_in_batch_percent": 100,
        "description": "Very pale, lightly kilned base malt. Clean, sweet, grainy.",
        "usage_notes": "Base of pale lagers, pilsners, Belgian and wheat beers.",
    },
    {
        "name": "Pale ale malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (5, 7),
        "yield_percent": 80,
        "max_in_batch_percent": 100,
        "description": "Pale base malt kilned a little darker than pilsner malt. Malty, lightly bready.",
        "usage_notes": "Base of most ales.",
    },
    {
        "name": "English pale ale malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (5, 7),
        "yield_percent": 81,
        "max_in_batch_percent": 100,
        "description": "Traditional British pale malt from a heritage barley variety. Rich, biscuity.",
        "usage_notes": "Base of bitters, English IPAs, porters and stouts.",
    },
    {
        "name": "Vienna malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (6, 9),
        "yield_percent": 80,
        "max_in_batch_percent": 100,
        "description": "Lightly toasted base malt. Gives a golden colour and a soft toasty maltiness.",
        "usage_notes": "Vienna lager, Märzen; adds depth to pale beers.",
    },
    {
        "name": "Munich malt, light",
        "type": "Grain",
        "category": "base malt",
        "ebc": (12, 18),
        "yield_percent": 79,
        "max_in_batch_percent": 100,
        "description": "Kilned base malt with a full, bready maltiness and an orange hue.",
        "usage_notes": "Bocks, Oktoberfest, dunkel; 10-20 % rounds out many ales.",
    },
    {
        "name": "Munich malt, dark",
        "type": "Grain",
        "category": "base malt",
        "ebc": (20, 30),
        "yield_percent": 78,
        "max_in_batch_percent": 80,
        "description": "Darker kilned Munich malt. Intense malt and bread-crust flavour.",
        "usage_notes": "Dunkel, bock, doppelbock, brown ales.",
    },
    {
        "name": "Wheat malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (3, 5),
        "yield_percent": 82,
        "max_in_batch_percent": 70,
        "description": "Pale malted wheat. Bready, improves head retention. No husk.",
        "usage_notes": "Wheat beers (50-70 %); a few percent helps the foam of any beer.",
    },
    {
        "name": "Rye malt",
        "type": "Grain",
        "category": "base malt",
        "ebc": (4, 8),
        "yield_percent": 80,
        "max_in_batch_percent": 50,
        "description": "Malted rye. Spicy, dry, a little earthy. Sticky mash.",
        "usage_notes": "Rye IPA, roggenbier. Above 20 % add rice hulls for the lauter.",
    },
    # Crystal / caramel malts, named in degrees Lovibond (the usual grade
    # numbers) with the EBC they stand for.
    {
        "name": "Crystal malt 20L (50 EBC)",
        "type": "Grain",
        "category": "crystal",
        "ebc": (50, 50),
        "yield_percent": 75,
        "max_in_batch_percent": 20,
        "aliases": ["Caramel malt 50 EBC", "Crystal 20"],
        "description": "Light crystal/caramel malt. Honey, light caramel sweetness, body.",
        "usage_notes": "Pale ales, blondes, lagers.",
    },
    {
        "name": "Crystal malt 40L (105 EBC)",
        "type": "Grain",
        "category": "crystal",
        "ebc": (105, 105),
        "yield_percent": 74,
        "max_in_batch_percent": 20,
        "aliases": ["Caramel malt 105 EBC", "Crystal 40"],
        "description": "Medium crystal/caramel malt. Caramel, toffee, amber colour.",
        "usage_notes": "Pale ales, IPAs, ambers, bitters.",
    },
    {
        "name": "Crystal malt 60L (160 EBC)",
        "type": "Grain",
        "category": "crystal",
        "ebc": (160, 160),
        "yield_percent": 74,
        "max_in_batch_percent": 15,
        "aliases": ["Caramel malt 160 EBC", "Crystal 60"],
        "description": "Medium-dark crystal/caramel malt. Rich caramel, light dried fruit.",
        "usage_notes": "Bitters, ambers, red ales, porters.",
    },
    {
        "name": "Crystal malt 120L (320 EBC)",
        "type": "Grain",
        "category": "crystal",
        "ebc": (320, 320),
        "yield_percent": 72,
        "max_in_batch_percent": 10,
        "aliases": ["Caramel malt 320 EBC", "Crystal 120"],
        "description": "Dark crystal/caramel malt. Burnt sugar, raisin, plum.",
        "usage_notes": "Dark ales, porters, stouts, old ales; small amounts.",
    },
    {
        "name": "Dextrin malt",
        "type": "Grain",
        "category": "specialty",
        "ebc": (2, 5),
        "yield_percent": 72,
        "max_in_batch_percent": 20,
        "description": "Very pale caramelised malt that adds body and foam without colour.",
        "usage_notes": "5-10 % in light beers for body and head retention.",
    },
    # Roasted
    {
        "name": "Chocolate malt",
        "type": "Grain",
        "category": "roasted",
        "ebc": (800, 1000),
        "yield_percent": 70,
        "max_in_batch_percent": 10,
        "description": "Roasted malt. Dark chocolate, coffee, without the sharpness of black malt.",
        "usage_notes": "Porters, stouts, brown and dark mild ales.",
    },
    {
        "name": "Debittered black malt",
        "type": "Grain",
        "category": "roasted",
        "ebc": (1200, 1400),
        "yield_percent": 70,
        "max_in_batch_percent": 5,
        "description": "Huskless or dehusked black malt. Deep colour with little roast bitterness.",
        "usage_notes": "Colour for schwarzbier, black IPA, dunkel; 1-5 %.",
    },
    {
        "name": "Roasted barley",
        "type": "Grain",
        "category": "roasted",
        "ebc": (1000, 1300),
        "yield_percent": 70,
        "max_in_batch_percent": 10,
        "description": "Unmalted barley roasted dark. Dry, sharp coffee-like roast.",
        "usage_notes": "The signature of dry Irish stout; 5-10 %.",
    },
    # Adjuncts (mashed)
    {
        "name": "Flaked oats",
        "type": "Adjunct",
        "category": "adjunct",
        "ebc": (2, 3),
        "yield_percent": 70,
        "max_in_batch_percent": 30,
        "description": "Rolled, gelatinised oats. Silky, full mouthfeel.",
        "usage_notes": "Oatmeal stout, hazy IPAs, witbier. Mash with a base malt.",
    },
    {
        "name": "Flaked wheat",
        "type": "Adjunct",
        "category": "adjunct",
        "ebc": (3, 4),
        "yield_percent": 77,
        "max_in_batch_percent": 40,
        "description": "Rolled, gelatinised unmalted wheat. Body, haze and head retention.",
        "usage_notes": "Witbier, lambic-style beers, hazy IPAs. Mash with a base malt.",
    },
    {
        "name": "Flaked maize",
        "type": "Adjunct",
        "category": "adjunct",
        "ebc": (1, 2),
        "yield_percent": 80,
        "max_in_batch_percent": 40,
        "description": "Rolled, gelatinised corn. Lightens body and flavour.",
        "usage_notes": "Cream ale, American and Mexican lagers, some bitters.",
    },
    # Sugars and extracts (dissolved, not mashed)
    {
        "name": "Table sugar (sucrose)",
        "type": "Sugar",
        "category": "sugar",
        "ebc": (0, 0),
        "yield_percent": 100,
        "max_in_batch_percent": 20,
        "recommend_mash": False,
        "description": "White cane or beet sugar. Fully fermentable; dries the beer out.",
        "usage_notes": "Belgian ales, double IPAs. Add to the boil.",
    },
    {
        "name": "Dextrose (corn sugar)",
        "type": "Sugar",
        "category": "sugar",
        "ebc": (0, 0),
        "yield_percent": 91,
        "max_in_batch_percent": 20,
        "recommend_mash": False,
        "description": "Glucose monohydrate. Fully fermentable, neutral.",
        "usage_notes": "Priming sugar for bottling, or in the boil to lighten the body.",
    },
    {
        "name": "Lactose",
        "type": "Sugar",
        "category": "sugar",
        "ebc": (0, 0),
        "yield_percent": 76,
        "max_in_batch_percent": 15,
        "recommend_mash": False,
        "description": "Milk sugar. Brewing yeast does not ferment it: sweetness and body stay in the beer.",
        "usage_notes": "Milk stout, pastry and milkshake beers. Add to the boil.",
    },
    {
        "name": "Dry malt extract, light",
        "type": "Dry Extract",
        "category": "extract",
        "ebc": (6, 10),
        "yield_percent": 95,
        "max_in_batch_percent": 100,
        "recommend_mash": False,
        "description": "Spray-dried pale wort. Extract brewing, starters, a gravity top-up.",
        "usage_notes": "Dissolve off the heat, then boil.",
    },
    {
        "name": "Liquid malt extract, light",
        "type": "Extract",
        "category": "extract",
        "ebc": (6, 10),
        "yield_percent": 78,
        "max_in_batch_percent": 100,
        "recommend_mash": False,
        "description": "Concentrated pale wort syrup (about 80 % solids).",
        "usage_notes": "Extract brewing. Add late in the boil to keep the colour light.",
    },
    # Cider: juice, and what goes into a must with it (docs/beverage-types.md).
    # A juice is measured in litres and ``potential`` is its own specific
    # gravity, so it is stated here rather than derived from a yield. A
    # sweetener the yeast does not ferment has no yield here when its effect
    # on a hydrometer is not a figure worth stating: it changes no ABV.
    {
        "name": "Apple juice (shop-bought, clear)",
        "type": "Juice",
        "category": "juice",
        "ebc": (0, 0),
        "potential": 1.047,
        "description": "Clear, pasteurised apple juice, about 11.5 Brix. Not from concentrate "
                       "where there is a choice.",
        "usage_notes": "Check the label: potassium sorbate (E202) or sodium benzoate (E211) "
                       "can keep it from fermenting. Vitamin C (E300) is fine. Measure the "
                       "gravity; juices run from about 1.040 to 1.055.",
    },
    {
        "name": "Apple juice (fresh pressed)",
        "type": "Juice",
        "category": "juice",
        "ebc": (0, 0),
        "potential": 1.050,
        "description": "Unpasteurised juice straight from the press, with its own wild yeast.",
        "usage_notes": "Sulphite it and wait a day before pitching, or let it ferment wild. "
                       "Measure the gravity; it depends on the apples and the year.",
    },
    {
        "name": "Pear juice",
        "type": "Juice",
        "category": "juice",
        "ebc": (0, 0),
        "potential": 1.048,
        "description": "For perry, or blended into a cider. Pears hold sorbitol, which yeast "
                       "does not ferment, so it finishes a little sweeter than apple.",
        "usage_notes": "Check the label for preservatives, as for apple juice.",
    },
    {
        "name": "Apple juice concentrate (70 Brix)",
        "type": "Sugar",
        "category": "juice concentrate",
        "ebc": (0, 0),
        "yield_percent": 70,
        "recommend_mash": False,
        "description": "Apple juice boiled down to a syrup. Raises the gravity and the apple "
                       "flavour together.",
        "usage_notes": "Weighed, like a sugar: a litre is about 1.35 kg. The sugar content is "
                       "its Brix.",
    },
    {
        "name": "Honey",
        "type": "Sugar",
        "category": "sugar",
        "ebc": (5, 20),
        "yield_percent": 76,
        "recommend_mash": False,
        "description": "About four fifths sugar, nearly all of it fermentable. With apple "
                       "juice it makes a cyser.",
        "usage_notes": "Stir into a little warm juice first. It ferments out and leaves "
                       "aroma, not sweetness.",
    },
    {
        "name": "Erythritol",
        "type": "Sugar",
        "category": "sweetener",
        "ebc": (0, 0),
        "recommend_mash": False,
        "description": "Sugar alcohol, about two thirds as sweet as sugar. Yeast does not "
                       "ferment it, so it sweetens a cider that is bottle conditioned.",
        "usage_notes": "Mark it as not fermentable. Add at packaging, to taste.",
    },
    {
        "name": "Xylitol",
        "type": "Sugar",
        "category": "sweetener",
        "ebc": (0, 0),
        "recommend_mash": False,
        "description": "Sugar alcohol, about as sweet as sugar. Yeast does not ferment it.",
        "usage_notes": "Mark it as not fermentable. Add at packaging, to taste. Toxic to dogs.",
    },
    {
        "name": "Stevia",
        "type": "Sugar",
        "category": "sweetener",
        "ebc": (0, 0),
        "recommend_mash": False,
        "description": "Very sweet plant extract used by the gram. Yeast does not ferment it.",
        "usage_notes": "Mark it as not fermentable. Dose a glass first: too much tastes of "
                       "liquorice.",
    },
]

# ---------------------------------------------------------------------------
# Hops
# ---------------------------------------------------------------------------
# Classic, non-proprietary varieties only. Alpha and beta acids are the usual
# published crop ranges; a brewer should use the figure on their own packet.
# ``type``: aroma, bittering or dual-purpose.

HOPS: List[Dict[str, Any]] = [
    {"name": "Saaz", "origin": "Czech Republic", "type": "aroma",
     "alpha": (2.5, 4.5, 3.5), "beta": (4.0, 6.0),
     "flavor_profile": ["spicy", "herbal", "earthy"],
     "beer_styles": "Czech pale lager, pilsner, Belgian ales",
     "description": "The classic noble hop of Bohemian pilsner. Soft, spicy and herbal."},
    {"name": "Hallertauer Mittelfrüh", "origin": "Germany", "type": "aroma",
     "alpha": (3.0, 5.5, 4.0), "beta": (3.0, 5.0),
     "aliases": ["Hallertau Mittelfrueh", "Hallertau"],
     "flavor_profile": ["floral", "spicy", "herbal"],
     "beer_styles": "German lagers, helles, weissbier",
     "description": "Noble German landrace hop. Mild, floral and gently spicy."},
    {"name": "Tettnanger", "origin": "Germany", "type": "aroma",
     "alpha": (2.5, 5.5, 4.0), "beta": (3.0, 5.0),
     "aliases": ["Tettnang"],
     "flavor_profile": ["floral", "herbal", "spicy"],
     "beer_styles": "German lagers, kölsch, wheat beers",
     "description": "Noble hop from Lake Constance. Delicate, floral, lightly spicy."},
    {"name": "Spalter", "origin": "Germany", "type": "aroma",
     "alpha": (2.5, 5.5, 4.0), "beta": (3.0, 5.0),
     "aliases": ["Spalt"],
     "flavor_profile": ["spicy", "woody", "herbal"],
     "beer_styles": "German lagers, altbier, kölsch",
     "description": "Noble hop from Spalt in Franconia. Mild and spicy."},
    {"name": "Perle", "origin": "Germany", "type": "dual-purpose",
     "alpha": (4.0, 9.0, 7.0), "beta": (3.0, 5.0),
     "flavor_profile": ["spicy", "herbal", "floral"],
     "beer_styles": "German lagers, wheat beers, pale ales",
     "description": "Clean bittering with a pleasant, minty-spicy aroma."},
    {"name": "Hallertauer Magnum", "origin": "Germany", "type": "bittering",
     "alpha": (11.0, 16.0, 13.5), "beta": (5.0, 7.0),
     "aliases": ["Magnum"],
     "flavor_profile": ["clean", "herbal"],
     "beer_styles": "Any style that needs clean bitterness",
     "description": "High-alpha bittering hop with a very clean, smooth bitterness."},
    {"name": "Northern Brewer", "origin": "Germany", "type": "dual-purpose",
     "alpha": (6.0, 10.0, 8.0), "beta": (3.0, 5.0),
     "flavor_profile": ["woody", "minty", "piney"],
     "beer_styles": "California common, porters, German lagers",
     "description": "Firm bittering with a woody, minty, slightly piney character."},
    {"name": "East Kent Goldings", "origin": "United Kingdom", "type": "aroma",
     "alpha": (4.0, 6.5, 5.0), "beta": (2.0, 3.5),
     "aliases": ["EKG", "Goldings"],
     "flavor_profile": ["honey", "earthy", "floral", "spicy"],
     "beer_styles": "Bitters, English pale ales, porters",
     "description": "The classic English aroma hop. Smooth, honeyed, earthy and floral."},
    {"name": "Fuggle", "origin": "United Kingdom", "type": "aroma",
     "alpha": (3.0, 6.0, 4.5), "beta": (2.0, 3.0),
     "aliases": ["Fuggles"],
     "flavor_profile": ["earthy", "woody", "grassy"],
     "beer_styles": "Bitters, milds, porters, stouts",
     "description": "Traditional English hop. Earthy, woody and mildly fruity."},
    {"name": "Challenger", "origin": "United Kingdom", "type": "dual-purpose",
     "alpha": (5.0, 9.0, 7.0), "beta": (3.5, 4.5),
     "flavor_profile": ["spicy", "cedar", "green tea"],
     "beer_styles": "Bitters, English ales, stouts",
     "description": "Versatile English hop. Clean bitterness, spicy and cedar-like aroma."},
    {"name": "Target", "origin": "United Kingdom", "type": "bittering",
     "alpha": (9.0, 12.5, 11.0), "beta": (4.0, 6.0),
     "flavor_profile": ["herbal", "spicy", "sage"],
     "beer_styles": "English ales, lagers",
     "description": "High-alpha English bittering hop with an intense herbal aroma."},
    {"name": "Cascade", "origin": "United States", "type": "dual-purpose",
     "alpha": (4.5, 8.0, 6.0), "beta": (4.5, 7.0),
     "flavor_profile": ["citrus", "grapefruit", "floral"],
     "beer_styles": "American pale ales, IPAs, ambers",
     "description": "The hop that defined American pale ale. Grapefruit and flowers."},
    {"name": "Centennial", "origin": "United States", "type": "dual-purpose",
     "alpha": (9.5, 11.5, 10.0), "beta": (3.5, 4.5),
     "flavor_profile": ["citrus", "floral", "lemon"],
     "beer_styles": "American IPAs, pale ales",
     "description": "Floral and lemony citrus; often called a stronger Cascade."},
    {"name": "Chinook", "origin": "United States", "type": "dual-purpose",
     "alpha": (11.0, 15.0, 13.0), "beta": (3.0, 4.0),
     "flavor_profile": ["pine", "spicy", "grapefruit"],
     "beer_styles": "American IPAs, pale ales, stouts",
     "description": "Piney, resinous and spicy with grapefruit; assertive bitterness."},
    {"name": "Columbus", "origin": "United States", "type": "bittering",
     "alpha": (14.0, 18.0, 15.5), "beta": (4.0, 6.0),
     "flavor_profile": ["pungent", "resinous", "earthy"],
     "beer_styles": "American IPAs, double IPAs, stouts",
     "description": "High-alpha hop. Pungent, resinous and earthy, also used late."},
    {"name": "Willamette", "origin": "United States", "type": "aroma",
     "alpha": (4.0, 6.0, 5.0), "beta": (3.0, 4.5),
     "flavor_profile": ["floral", "earthy", "spicy"],
     "beer_styles": "American and English ales, porters",
     "description": "American take on Fuggle. Mild, floral, earthy and slightly fruity."},
    {"name": "Styrian Golding (Savinjski)", "origin": "Slovenia", "type": "aroma",
     "alpha": (2.5, 6.0, 4.0), "beta": (2.0, 3.5),
     "aliases": ["Savinjski Golding", "Styrian Goldings"],
     "flavor_profile": ["earthy", "spicy", "floral"],
     "beer_styles": "Belgian ales, saisons, English ales, lagers",
     "description": "Slovenian Fuggle descendant. Delicate, earthy and resinous."},
    {"name": "Nugget", "origin": "United States", "type": "bittering",
     "alpha": (11.0, 14.0, 13.0), "beta": (4.0, 6.0),
     "flavor_profile": ["herbal", "spicy", "woody"],
     "beer_styles": "American ales, stouts, barley wines",
     "description": "Heavy, clean bittering hop with a mild herbal aroma."},
    {"name": "Sterling", "origin": "United States", "type": "aroma",
     "alpha": (4.5, 9.0, 7.0), "beta": (4.0, 6.0),
     "flavor_profile": ["herbal", "spicy", "citrus"],
     "beer_styles": "Pilsners, lagers, saisons, golden ales",
     "description": "Saaz-like American hop. Herbal and spicy with a hint of citrus."},
    {"name": "Mount Hood", "origin": "United States", "type": "aroma",
     "alpha": (3.0, 8.0, 5.5), "beta": (5.0, 8.0),
     "flavor_profile": ["herbal", "spicy", "floral"],
     "beer_styles": "German-style lagers, wheat beers, pale ales",
     "description": "American hop in the Hallertauer mould. Mild, clean and spicy."},
]

# ---------------------------------------------------------------------------
# Yeasts
# ---------------------------------------------------------------------------
# Generic yeast types, not any lab's strains: a brewer picks the closest one
# and adds the packet they actually bought. Attenuation is apparent, in %;
# temperatures in degrees C (the usual working range and the sweet spot).

YEASTS: List[Dict[str, Any]] = [
    {"name": "Clean American ale", "type": "Ale",
     "attenuation": (73, 80, 77), "temp": (15, 22), "temp_optimal": (17, 20),
     "flocculation": "Medium", "alcohol_tolerance": 11,
     "esters": False, "phenols": False,
     "beer_styles": "American pale ale, IPA, amber, stout, most clean ales",
     "description": "Neutral, clean ale yeast that lets malt and hops show."},
    {"name": "English ale", "type": "Ale",
     "attenuation": (65, 73, 69), "temp": (16, 22), "temp_optimal": (18, 20),
     "flocculation": "High", "alcohol_tolerance": 10,
     "esters": True, "phenols": False,
     "beer_styles": "Bitter, ESB, mild, porter, English IPA",
     "description": "Fruity esters and a malty finish; drops clear quickly."},
    {"name": "German lager", "type": "Lager",
     "attenuation": (73, 80, 77), "temp": (9, 14), "temp_optimal": (10, 12),
     "flocculation": "Medium", "alcohol_tolerance": 10,
     "esters": False, "phenols": False,
     "beer_styles": "Pilsner, helles, Märzen, bock, most lagers",
     "description": "Clean, crisp lager yeast. Benefits from a diacetyl rest and cold conditioning."},
    {"name": "Kölsch / altbier", "type": "Hybrid",
     "attenuation": (72, 78, 75), "temp": (13, 20), "temp_optimal": (15, 18),
     "flocculation": "Low", "alcohol_tolerance": 10,
     "esters": True, "phenols": False,
     "beer_styles": "Kölsch, altbier, cream ale",
     "description": "German ale yeast fermented cool: lager-like crispness with a faint fruitiness."},
    {"name": "Belgian ale", "type": "Ale",
     "attenuation": (74, 82, 78), "temp": (18, 26), "temp_optimal": (19, 23),
     "flocculation": "Medium", "alcohol_tolerance": 12,
     "esters": True, "phenols": True,
     "beer_styles": "Dubbel, tripel, Belgian blond, strong dark ale",
     "description": "Fruity and spicy abbey-style yeast; handles strong worts."},
    {"name": "Witbier", "type": "Ale",
     "attenuation": (72, 80, 76), "temp": (18, 24), "temp_optimal": (19, 22),
     "flocculation": "Low", "alcohol_tolerance": 10,
     "esters": True, "phenols": True,
     "beer_styles": "Witbier, spiced ales",
     "description": "Belgian wheat-beer yeast. Light phenolic spice, soft fruit, stays hazy."},
    {"name": "Hefeweizen", "type": "Ale",
     "attenuation": (70, 78, 74), "temp": (17, 24), "temp_optimal": (18, 21),
     "flocculation": "Low", "alcohol_tolerance": 10,
     "esters": True, "phenols": True,
     "beer_styles": "Weissbier, dunkelweizen, weizenbock",
     "description": "Banana esters and clove phenols; warmer means more banana."},
    {"name": "Saison", "type": "Ale",
     "attenuation": (82, 92, 87), "temp": (20, 32), "temp_optimal": (22, 28),
     "flocculation": "Low", "alcohol_tolerance": 12,
     "esters": True, "phenols": True,
     "beer_styles": "Saison, farmhouse ales",
     "description": "Very dry, peppery and fruity farmhouse yeast. Likes it warm."},
    {"name": "Kveik", "type": "Ale",
     "attenuation": (74, 82, 78), "temp": (25, 40), "temp_optimal": (30, 37),
     "flocculation": "High", "alcohol_tolerance": 12,
     "esters": True, "phenols": False,
     "beer_styles": "Norwegian farmhouse ales, pale ales, IPAs",
     "description": "Norwegian farmhouse yeast. Ferments very hot and fast with clean to fruity results."},
    {"name": "Wine / cider", "type": "Wine",
     "attenuation": (90, 100, 95), "temp": (12, 30), "temp_optimal": (15, 22),
     "flocculation": "High", "alcohol_tolerance": 18,
     "esters": False, "phenols": False,
     "beer_styles": "Cider, mead, wine, bottle conditioning of strong beers",
     "description": "Neutral, high-tolerance yeast that ferments dry."},
]

# ---------------------------------------------------------------------------
# Miscs
# ---------------------------------------------------------------------------
# ``type`` and ``use`` are the words the batch planner's misc card maps
# (components/batch/planning/MiscCard.vue): Fining, Water Agent, Nutrient /
# Mash, Boil, Primary, Bottling.

MISCS: List[Dict[str, Any]] = [
    {"name": "Kettle finings (Irish moss / carrageenan)", "type": "Fining", "use": "Boil",
     "amount": (4, "g"), "per_litre": 0.2,
     "use_for": "Clearer wort and beer: helps proteins drop out in the boil",
     "description": "Seaweed-based kettle fining, as flakes or tablets.",
     "usage_notes": "Last 10-15 minutes of the boil. Tablets: about 1 per 20-40 L."},
    {"name": "Gypsum (calcium sulfate)", "type": "Water Agent", "use": "Mash",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Adds calcium and sulfate: a drier, crisper hop bitterness",
     "description": "CaSO4 . 2H2O. 1 g in 1 L adds about 233 ppm calcium and 558 ppm sulfate.",
     "usage_notes": "Add to the mash or strike water; let the water calculator size it."},
    {"name": "Calcium chloride", "type": "Water Agent", "use": "Mash",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Adds calcium and chloride: a fuller, rounder malt character",
     "description": "CaCl2 . 2H2O. 1 g in 1 L adds about 273 ppm calcium and 482 ppm chloride.",
     "usage_notes": "Add to the mash or strike water; let the water calculator size it."},
    {"name": "Lactic acid (80 %)", "type": "Water Agent", "use": "Mash",
     "amount": (2, "ml"), "per_litre": 0.1,
     "use_for": "Lowers mash and sparge pH",
     "description": "Food-grade lactic acid solution.",
     "usage_notes": "Add a little at a time and measure; the mash pH tool estimates the dose."},
    {"name": "Yeast nutrient", "type": "Nutrient", "use": "Boil",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Healthier fermentation: nitrogen, zinc, vitamins",
     "description": "Generic yeast nutrient blend.",
     "usage_notes": "Last 10-15 minutes of the boil, or in a starter."},
    {"name": "Campden tablet", "type": "Water Agent", "use": "Mash",
     "amount": (1, "tablet"), "per_litre": None,
     "use_for": "Removes chlorine and chloramine from tap water",
     "description": "Potassium or sodium metabisulfite tablet.",
     "usage_notes": "One crushed tablet treats about 75 L of water; stir and wait a few minutes."},
    # Cider additives (docs/beverage-types.md). ``type`` and ``use`` are the
    # words the cider recipe editor offers (lib/beverageTypes.ts).
    {"name": "Campden (potassium metabisulphite, E224)", "type": "Stabiliser", "use": "Must",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Sulphite: knocks back wild yeast and bacteria in the must, and guards "
                "against oxidation",
     "description": "Potassium metabisulphite, as powder or Campden tablets (about 0.44 g each).",
     "usage_notes": "About 1 tablet per 4.5 L of juice, or 1 g of powder per 10 L. Stir in, "
                    "cover loosely and wait 24 hours before pitching the yeast."},
    {"name": "Potassium sorbate (E202)", "type": "Stabiliser", "use": "Stabilise",
     "amount": (4, "g"), "per_litre": 0.2,
     "use_for": "Keeps the remaining yeast from multiplying, so a sweetened cider stays sweet",
     "description": "Stabiliser. It stops yeast from breeding; it does not kill it.",
     "usage_notes": "After fermentation has finished and the cider has cleared, together with "
                    "sulphite. Wait 24 hours before sweetening. Sulphite alone is not enough."},
    {"name": "Pectic enzyme", "type": "Enzyme", "use": "Must",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Breaks down pectin: a clearer cider and more juice from pulp",
     "description": "Pectinase, as powder or liquid.",
     "usage_notes": "Into the must before the yeast; follow the dose on the packet. Sulphite "
                    "slows it, so add it 12 hours after the Campden."},
    {"name": "Yeast nutrient (for juice)", "type": "Nutrient", "use": "Must",
     "amount": (5, "g"), "per_litre": 0.25,
     "use_for": "Nitrogen for the yeast: juice has little, and a starved ferment smells of "
                "sulphur",
     "description": "Generic nutrient blend (diammonium phosphate with yeast hulls and vitamins).",
     "usage_notes": "Into the must at pitching, or half then and half a few days in."},
    {"name": "Acid blend", "type": "Acid", "use": "Must",
     "amount": (10, "g"), "per_litre": 0.5,
     "use_for": "Sharpness: lifts a flat, low-acid juice",
     "description": "Malic, citric and tartaric acid, mixed. Malic acid alone is the apple's own.",
     "usage_notes": "To taste, a little at a time; it cannot be taken out again."},
    {"name": "Wine tannin", "type": "Tannin", "use": "Must",
     "amount": (2, "g"), "per_litre": 0.1,
     "use_for": "Bite and body: what dessert-apple juice lacks next to cider apples",
     "description": "Grape or oak tannin powder.",
     "usage_notes": "Dissolve in a little warm water first. To taste, 1 to 4 g in 20 L."},
]

__all__ = ["FERMENTABLES", "HOPS", "YEASTS", "MISCS"]
