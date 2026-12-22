"""A small, self-written style table for the demo (release phase 3).

Twenty broad beer styles and one cider style, so demo recipes have a style
out of the box. Every
description is written for HoppyBrew in plain words; nothing here is copied
from the BJCP or Brewers Association guidelines, whose text is not ours to
ship. The ranges are rounded, typical values for each family of beer, not any
guideline's official numbers. For the full guidelines, use the BA/WBC refresh
on the Styles page.

Each entry: (name, family, og range, fg range, abv range, ibu range,
ebc colour range, description).
"""

DEMO_STYLES = [
    ("American IPA", "Pale and hoppy", (1.056, 1.070), (1.008, 1.014), (5.5, 7.5),
     (40, 70), (10, 28), "A strong pale ale built around bright, citrusy and piney hops, "
     "dry enough that the bitterness lingers."),
    ("West Coast IPA", "Pale and hoppy", (1.058, 1.072), (1.006, 1.012), (6.0, 7.5),
     (50, 80), (8, 18), "The leaner, drier, clearer cousin of the American IPA, with a "
     "firm bitter finish."),
    ("American Pale Ale", "Pale and hoppy", (1.045, 1.060), (1.008, 1.014), (4.5, 6.2),
     (30, 50), (10, 24), "An easy-drinking pale ale where American hops lead and a light "
     "biscuity malt follows."),
    ("English Bitter", "British ale", (1.032, 1.048), (1.007, 1.012), (3.2, 4.8),
     (25, 40), (16, 32), "A session ale from British pubs: toasty malt, earthy hops, "
     "a little fruit from the yeast."),
    ("Irish Dry Stout", "Dark ale", (1.036, 1.050), (1.007, 1.012), (3.8, 5.0),
     (25, 45), (50, 80), "Black, dry and roasty, with a coffee-like edge and a creamy head."),
    ("Porter", "Dark ale", (1.044, 1.060), (1.010, 1.016), (4.5, 6.5),
     (20, 40), (40, 70), "A brown-to-black ale where chocolate and caramel malt meet "
     "a gentle roast."),
    ("German Pilsner", "Pale lager", (1.044, 1.052), (1.008, 1.013), (4.4, 5.2),
     (25, 45), (4, 10), "A crisp, very pale lager with a flowery, spicy hop aroma and a "
     "clean, bitter finish."),
    ("Helles", "Pale lager", (1.044, 1.050), (1.006, 1.012), (4.6, 5.4),
     (16, 22), (6, 10), "A soft, bready golden lager; malt first, hops just for balance."),
    ("Kolsch", "Hybrid", (1.044, 1.050), (1.007, 1.011), (4.4, 5.2),
     (18, 30), (6, 10), "A delicate golden ale fermented cool, so it drinks almost like "
     "a lager."),
    ("Hefeweizen", "Wheat beer", (1.044, 1.052), (1.010, 1.014), (4.3, 5.6),
     (8, 15), (4, 12), "A cloudy wheat beer whose yeast gives banana and clove, with "
     "lively carbonation."),
    ("Witbier", "Wheat beer", (1.044, 1.052), (1.008, 1.012), (4.5, 5.5),
     (8, 20), (4, 8), "A hazy, pale wheat ale spiced with coriander and orange peel."),
    ("Belgian Dubbel", "Belgian ale", (1.062, 1.075), (1.008, 1.018), (6.0, 7.6),
     (15, 25), (20, 34), "A reddish-brown abbey-style ale: dark fruit, caramel and a "
     "warming, spicy yeast."),
    ("Belgian Tripel", "Belgian ale", (1.075, 1.085), (1.008, 1.014), (7.5, 9.5),
     (20, 40), (8, 14), "Strong and golden yet dry, with peppery yeast and a deceptive "
     "lightness."),
    ("Saison", "Belgian ale", (1.048, 1.065), (1.002, 1.008), (5.0, 7.0),
     (20, 35), (6, 14), "A very dry, fizzy farmhouse ale with peppery, fruity yeast."),
    ("Amber Ale", "Amber and brown", (1.045, 1.060), (1.010, 1.015), (4.5, 6.2),
     (25, 40), (20, 34), "Caramel malt and moderate hops in balance; a step darker and "
     "rounder than a pale ale."),
    ("Brown Ale", "Amber and brown", (1.040, 1.052), (1.008, 1.013), (4.2, 5.4),
     (20, 30), (24, 44), "Nutty, toffee-like malt with low bitterness."),
    ("Oatmeal Stout", "Dark ale", (1.045, 1.065), (1.010, 1.018), (4.2, 5.9),
     (25, 40), (44, 80), "A smooth, full stout; oats give a silky body to the roast."),
    ("Imperial Stout", "Dark ale", (1.075, 1.115), (1.018, 1.030), (8.0, 12.0),
     (50, 90), (60, 80), "Big, black and intense: roast, dark fruit and warming alcohol."),
    ("New England IPA", "Pale and hoppy", (1.060, 1.085), (1.010, 1.015), (6.0, 9.0),
     (25, 60), (6, 14), "Hazy and juicy; late and dry hops give tropical fruit with "
     "soft bitterness."),
    ("Czech Dark Lager", "Dark lager", (1.044, 1.060), (1.013, 1.017), (4.4, 5.8),
     (18, 34), (34, 70), "A dark, smooth lager: caramel and light roast, clean finish."),
]

# Which demo recipe (seed_data.RECIPES name) gets which style above.
# The same for cider: (name, family, og range, fg range, abv range,
# description). A cider has no bitterness or colour range. Written for the
# demo like the beer styles above; nothing is copied from a guideline.
DEMO_CIDER_STYLES = [
    ("Apple Cider", "Cider", (1.045, 1.065), (0.995, 1.012), (4.5, 8.0),
     "Fermented apple juice, from bone dry to gently sweetened. Pale and crisp, with the "
     "apple in the aroma and a clean, tart finish."),
]

RECIPE_STYLE = {
    "American IPA": "American IPA",
    "Irish Dry Stout": "Irish Dry Stout",
    "German Pilsner": "German Pilsner",
    "Hefeweizen": "Hefeweizen",
    "English Bitter": "English Bitter",
    "Belgian Dubbel": "Belgian Dubbel",
    "American Pale Ale": "American Pale Ale",
    "Porter": "Porter",
    "Kolsch": "Kolsch",
    "West Coast IPA": "West Coast IPA",
    "Medium Apple Cider": "Apple Cider",
}
