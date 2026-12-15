"""Our own product categories and tags for the supplier catalogue (#711).

The paths and names are the shops' own, as the scrapers store them (one
shop's live rows, the other shops' sitemaps and breadcrumbs).
"""

import pytest

from modules import product_taxonomy as tx


# ----------------------------------------------------------------------
# The tree
# ----------------------------------------------------------------------


def test_every_subcategory_key_is_unique_across_the_tree():
    keys = [s.key for c in tx.TREE for s in c.subcategories]
    assert len(keys) == len(set(keys))
    assert not set(keys) & set(tx.CATEGORY_LABELS)


def test_every_rule_points_into_the_tree():
    for _stems, sub, _specific in tx._PATH_RULES:
        assert sub in tx.SUBCATEGORY_PARENT, sub
    for rules in (tx._NAME_RULES, tx._INGREDIENT_NAME_RULES):
        for _stems, sub in rules:
            assert sub in tx.SUBCATEGORY_PARENT, sub
    for sub in tx._COARSE_FALLBACK.values():
        assert sub in tx.SUBCATEGORY_PARENT
    assert tx.FALLBACK_SUBCATEGORY in tx.SUBCATEGORY_PARENT


def test_the_owner_s_groups_are_there():
    assert list(tx.CATEGORY_LABELS) == [
        "ingredients", "brewing", "fermentation", "measuring", "cleaning", "bottling",
        "kegging", "dispensing", "fittings", "seals-parts", "other",
    ]


# ----------------------------------------------------------------------
# Text
# ----------------------------------------------------------------------


def test_normalise_takes_accents_and_punctuation_off():
    assert tx.normalise("Varenie piva > Kvasné nádoby") == "varenie piva kvasne nadoby"
    assert tx.normalise("Sörélesztők") == "sorelesztok"
    assert tx.normalise("„O\" KRÚŽOK") == "o kruzok"
    assert tx.normalise(None) == ""


def test_stems_match_at_a_word_start_only():
    assert tx.has_stem("sudy a kyvety", ("sud",))
    assert not tx.has_stem("zasuvka", ("sud",))
    assert tx.has_stem("kvasnych nadob", ("kvasn nadob",))
    assert tx.has_stem("ph", ("ph$",))
    assert not tx.has_stem("phantom", ("ph$",))
    # Hungarian compounds: a "*" stem matches inside a word.
    assert tx.has_stem("sorelesztok", ("*eleszto",))
    assert not tx.has_stem("sorelesztok", ("eleszto",))


# ----------------------------------------------------------------------
# Shop category paths
# ----------------------------------------------------------------------


@pytest.mark.parametrize("path, expected", [
    # A Slovak shop, live paths
    ("Varenie piva > Chmeľ", "hops"),
    ("Varenie piva > Kvasinky", "yeast"),
    ("Varenie piva > Slady", "malts"),
    ("Varenie piva > Šrotovanie", "milling"),
    ("Varenie piva > Scedzovanie", "mashing-lautering"),
    ("Varenie piva > Kvasenie a ležanie > Kvasné nádoby", "fermenters"),
    ("Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "fermenter-accessories"),
    ("Varenie piva > Minipivovary > Varné kotly", "brewing-systems"),
    ("Varenie piva > Minipivovary > Príslušenstvo", "brewing-accessories"),
    ("Varenie piva > Mikropivovary a koncentráty > Mladinové koncentráty", "sugars-extracts"),
    ("Varenie piva > Mikropivovary a koncentráty > Kvasné cukry a iné", "sugars-extracts"),
    ("Varenie piva > Mikropivovary a koncentráty > Mikropivovary", "brewing-systems"),
    ("Chladenie > Chladenie mladiny", "wort-chilling"),
    ("Chladenie > Chladenie piva", "kegerators"),
    ("Meranie > Hustomery", "gravity"),
    ("Meranie > Teplomery", "thermometers"),
    ("Meranie > Ph", "ph-testing"),
    ("Meranie > Váhy", "scales"),
    ("Narážače > Narážače na KEG sudy", "couplers"),
    ("Narážače > Narážače na kyvety", "couplers"),
    ("Narážače > Náhradné diely na narážačov", "couplers"),
    ("Sudy a kyvety > Keg sudy", "kegs"),
    ("Sudy a kyvety > Kyvety", "kegs"),
    ("Sudy a kyvety > Polykegy", "kegs"),
    ("Tesnenie > O krúžky", "seals"),
    ("Tesnenie > Pre sudy a kyvety", "seals"),
    ("Tesnenie > Pre výčapné kohúty", "seals"),
    ("Tlakovanie > Bombičky a tlakové fľaše", "co2-regulators"),
    ("Tlakovanie > Redukčné ventily", "co2-regulators"),
    ("Tlakovanie > Redukcia závitu", "co2-regulators"),
    ("Tlakovanie > Rozdeľovače tlaku", "co2-regulators"),
    ("Tlakovanie > Hradiace ventily", "pressure-fermentation"),
    ("Tlakovanie > Čerpadlá", "pumps"),
    ("Spojovací materiál > Camlock a Clamp", "tri-clamp"),
    ("Spojovací materiál > Hadice", "hoses"),
    ("Spojovací materiál > Spony a klúče", "clamps-tools"),
    ("Spojovací materiál > Fitingy nerez", "threaded-fittings"),
    ("Spojovací materiál > Rýchlospojky > Gulové Kohúty", "valves"),
    ("Spojovací materiál > Rýchlospojky > Spätné klapky", "valves"),
    ("Spojovací materiál > Rýchlospojky > So závitom", "quick-connectors"),
    ("Spojovací materiál > Rýchlospojky > Priechodky", "quick-connectors"),
    ("Výčapné kohúty > Výčapné kohúty", "taps"),
    ("Výčapné kohúty > Náhradné diely na výčapné kohúty", "taps"),
    ("Výčapné kohúty > Šróbenie", "taps"),
    ("Výčapné zariadenia > Kegerátory", "kegerators"),
    ("Výčapné zariadenia > Párty pípy", "kegerators"),
    ("Výčapné zariadenia > LINDR Kompletne zostavy > PYGMY 20/K", "kegerators"),
    ("Odkvapové misky", "drip-trays"),
    ("Plničky KEG a PET fliaš", "bottle-fillers"),
    ("Sanitácia", "cleaners-sanitisers"),
    ("Darčekové poukazy", "gifts"),
    # A Hungarian shop
    ("Alapanyagok > Komlók", "hops"),
    ("Alapanyagok > Maláták és pelyhek", "malts"),
    ("Alapanyagok > Sörélesztők", "yeast"),
    ("Malátaroppantók és malmok", "milling"),
    ("Erjesztés, Fermentálás > Rozsdamentes acél erjesztőtartályok", "fermenters"),
    ("Nyomás alatti erjesztés és kiegészítők", "pressure-fermentation"),
    ("Hőmérséklet-szabályozás és glikolhűtők", "temperature-control"),
    ("KEG fejek és Ball Lock csatlakozók", "couplers"),
    ("CO2 és Nitrogén technika", "co2-regulators"),
    ("Sörcsapok és csaptornyok", "taps"),
    ("Koronazárók, kupakok és dugók", "caps-closures"),
    ("Palacktöltők és dobozológépek", "bottle-fillers"),
    ("Tisztító- és fertőtlenítőszerek", "cleaners-sanitisers"),
    ("Vízkezelés", "water-treatment"),
    ("Sör- és borszűrők", "filtration"),
    ("Sörsűrítmények (Beer Kitek)", "beer-kits"),
    # A Czech shop
    ("Sanitace > Přípravky", "cleaners-sanitisers"),
    ("Tlakování > Manometry", "pressure-gauges"),
    ("Sudy a kyvety > Příslušenství pro kyvety", "keg-accessories"),
    ("Výčepní zařízení > Kegerátory", "kegerators"),
    ("Spojovací materiál > Kulové kohouty", "valves"),
    ("Těsnění > Plochá", "seals"),
    # An English-language shop, from its category slugs
    ("Yeast and bacteria", "yeast"),
    ("Fermentation vessels", "fermenters"),
    ("Crown caps", "caps-closures"),
    ("Couplers reductions", "threaded-fittings"),
    ("Refractometers", "gravity"),
    ("Electric brew kettles", "brewing-systems"),
    ("Gas burners accessories", "brewing-accessories"),
    ("Hop bags filters", "brewing-accessories"),
    ("Malt extracts", "sugars-extracts"),
    ("Yeast nutrients", "additives"),
    ("Brewing water treatment", "water-treatment"),
    ("Extract beer kits", "beer-kits"),
    ("Starter kits", "starter-kits"),
    ("Press bags accessories", "wine-cider-crafts"),
    ("Books magazines", "books-courses"),
    # Another Slovak shop, from its category slugs
    ("Minikegy", "kegs"),
    ("Nitro cold brew", "soda-cold-brew"),
    ("Dzbany", "glassware"),
    ("Bombicky", "co2-regulators"),
    # A third Slovak shop, from its category URLs
    ("Pre vyrobcov > Vyroba piva > Chmel chmelove pelety", "hops"),
    ("Pre vyrobcov > Vyroba piva > Mlyny na slad a prislusenstvo", "milling"),
    ("Pre vyrobcov > Korkove stuple zatky > Korunkove uzavery > 26 mm pre pivove flase", "caps-closures"),
    ("Pre vyrobcov > Plnenie flias > Sifony a doplnky", "racking"),
    ("Pre vyrobcov > Vyroba piva > Pivovarnicke doplnky > Mineralne soli", "water-treatment"),
    ("Pre vyrobcov > Cistiace zariadenia > Cistiace prostriedky", "cleaners-sanitisers"),
])
def test_shop_paths_map_onto_our_tree(path, expected):
    result = tx.classify_path(path)
    assert result is not None, path
    assert result[0] == expected


@pytest.mark.parametrize("path", ["", None, "Other", "Brand", "Produkt", "Akční produkty"])
def test_a_path_that_names_nothing_gives_nothing(path):
    assert tx.classify_path(path) is None


def test_broad_and_specific_sections():
    assert tx.classify_path("Varenie piva > Chmeľ") == ("hops", True)
    # A shop's accessories section lets the name choose.
    assert tx.classify_path("Varenie piva > Minipivovary > Príslušenstvo") == ("brewing-accessories", False)
    assert tx.classify_path("Plničky KEG a PET fliaš") == ("bottle-fillers", False)
    # A broad section under a specific one in another group stays itself.
    assert tx.classify_path("Plnenie flias > Trubky hadice > Pvc hadice") == ("hoses", False)


# ----------------------------------------------------------------------
# Products
# ----------------------------------------------------------------------


@pytest.mark.parametrize("name, path, coarse, expected", [
    # A specific path decides.
    ("Citra pelety 2022- 50G", "Varenie piva > Chmeľ", "hop", "hops"),
    ("NARÁŽAČ PLOCHÝ (A-TYPE)", "Narážače > Narážače na KEG sudy", "equipment", "couplers"),
    # A keg part in the shop's "Kegs" section is a keg part.
    ("Uzáver kyvety Ball Lock NC 1/4 – plyn", "Sudy a kyvety > Kyvety", "equipment", "keg-accessories"),
    ("KYVETA 19L S POISTNÝM VENTILOM", "Sudy a kyvety > Kyvety", "equipment", "kegs"),
    ("MiniKEG 5l s výčapným kohútom", "Sudy a kyvety > Keg sudy", "equipment", "kegs"),
    # A broad path lets the name choose.
    ("Tesnenie silikónové Tri Clamp 50,5mm (1,5″)",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "equipment", "seals"),
    ("Nerezová objímka Tri-CLAMP 50,5mm (1,5″)",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "equipment", "tri-clamp"),
    ("FERMZILLA – TLAKOVACIA SADA – Nerez",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "equipment", "pressure-fermentation"),
    ("Ferminátor XL Chladiaci box",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "equipment", "temperature-control"),
    # ... but a FermZilla lid among fermenter accessories is not a fermenter.
    ("FermZilla náhradné viečko",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob", "equipment", "fermenter-accessories"),
    ("Poklica pre Brewzilla 35 GEN 4", "Varenie piva > Minipivovary > Príslušenstvo", "equipment",
     "brewing-accessories"),
    ("Pivné zátky Červené – 100ks", "Plničky KEG a PET fliaš", "equipment", "caps-closures"),
    ("Ručný zátkovač stojanový 26mm", "Plničky KEG a PET fliaš", "equipment", "cappers"),
    ("Plnička KEG suda BAJONET", "Plničky KEG a PET fliaš", "equipment", "keg-fillers"),
    ("Chemipro OXI 1000G", "Sanitácia", "equipment", "cleaners-sanitisers"),
    ("Kefa na umývanie pivných flaší", "Sanitácia", "equipment", "cleaning-tools"),
    ("MANOMETER 0-2,7 BAR S VSUVKOU 8MM", "Meranie", "equipment", "pressure-gauges"),
    # The broad path is the answer when the name says nothing.
    ("Pigtailová vzorkovacia cievka", "Spojovací materiál", "equipment", "fermenter-accessories"),
    # No path: the name, then the coarse category.
    ("CASCADE Pelety", None, "hop", "hops"),
    ("SLAD PLZENSKÝ", None, "fermentable", "malts"),
    ("LAKTÓZA - MLIEČNY CUKOR", None, "misc", "sugars-extracts"),
    ("DUBOVÉ CHIPSY OPÉRA", None, "misc", "additives"),
    ("Servomyces, Yeast Nutrition, 10 g", None, "yeast", "additives"),
    ("SafAle WB-06 11g", None, "yeast", "yeast"),
    ("Sáčok na chmelenie (hop sock)", None, "equipment", "brewing-accessories"),
    ("Vložka filtru KegLand 1 mikrón", None, "equipment", "filtration"),
    ("Something unheard of", None, "hop", "hops"),
    ("Something unheard of", None, "equipment", "other-misc"),
    ("Something unheard of", None, None, "other-misc"),
    # An equipment row in a shop's "Doplnky" (at one shop: accessories) is not
    # a brewing additive.
    ("Redukčný ventil CO2 mini", "Doplnky", "equipment", "co2-regulators"),
    ("Grilovací kameň", "Doplnky", "equipment", "other-misc"),
    # ... while the malt basket of a brewing system is not malt.
    ("Kôš na Slad Brewster Beacon 40", None, "equipment", "mashing-lautering"),
    # The Hungarian shop calls every row equipment: a specific ingredient
    # section still wins when nothing else fits.
    ("Fermentis SafAle F-2 palackos utóerjesztő élesztő, 20 g", "Alapanyagok > Sörélesztők",
     "equipment", "yeast"),
    ("Brewferm malátacsomag – WEIZEN bajor búzasör (20 l-hez)",
     "Sörfőző csomagok és receptek > Roppantott malátacsomagok (All-Grain)", "equipment", "beer-kits"),
    # "Sörléhűtők és szivattyúk" is wort chillers and pumps, not beer coolers.
    ("Ellenáramú sörléhűtő", "Sörfőző gépek és eszközök > Sörléhűtők és szivattyúk", "equipment",
     "wort-chilling"),
    ("Brewferm Booster mágneses hajtású szivattyú", "Sörfőző gépek és eszközök > Sörléhűtők és szivattyúk",
     "equipment", "pumps"),
    ("LalBrew CBC-1 élesztő 11 g", None, None, "yeast"),
    # The Hungarian shop's mixed sections: the Hungarian name decides.
    ("Egész fahéjrúd (Cinnamomum cassia) 100 g", "Alapanyagok > Fűszerek, cukrok és derítőszerek",
     "fermentable", "additives"),
    ("Sörfőző cukor: laktóz / tejcukor 500 g", "Alapanyagok > Fűszerek, cukrok és derítőszerek",
     "fermentable", "sugars-extracts"),
    ("Blichmann QuickCarb gyorskarbonizáló rendszer",
     "Sörcsapolás és KEG technika > KEG hordók, Mini Kegek és Growlerek", "equipment", "keg-fillers"),
    ("Neoprén hőszigetelő köpeny Cornelius keghez",
     "Sörcsapolás és KEG technika > KEG hordók, Mini Kegek és Growlerek", "equipment", "keg-accessories"),
    ("Soda keg (Cornelius típusú) nyomásálló hordó 19 l",
     "Sörcsapolás és KEG technika > KEG hordók, Mini Kegek és Growlerek", "equipment", "kegs"),
    ("Rozsdamentes acél könyökidom 3/4\"",
     "Sörcsapolás és KEG technika > Gyorscsatlakozók, tömlők és fittingek", "equipment", "threaded-fittings"),
    ("Ss Brewtech golyóscsap 3/8\" lefejtő karral",
     "Sörcsapolás és KEG technika > Gyorscsatlakozók, tömlők és fittingek", "equipment", "valves"),
    ("Acélspirál-erősítésű élelmiszeripari PVC tömlő 20 mm (folyóméter)",
     "Sörcsapolás és KEG technika > Gyorscsatlakozók, tömlők és fittingek", "equipment", "hoses"),
    ("Brewferm sörfőző fajsúlymérő 2 skálával", "Tisztítás, mérés és vízkezelés > Mérőeszközök és műszerek",
     "equipment", "gravity"),
    # A fermenter's parts are its accessories, wherever the shop lists them ...
    ("Predlžovacie nohy Conicus Pro – 30 cm (3 ks)", "Varenie piva > Kvasenie a ležanie > Kvasné nádoby",
     "equipment", "fermenter-accessories"),
    ("Špirálový chladič Conicus Basic CKT fermentor 55l", "Varenie piva > Kvasenie a ležanie > Kvasné nádoby",
     "equipment", "temperature-control"),
    ("Conicus Pro – izolačný plášť 55l", "Varenie piva > Minipivovary > Príslušenstvo", "equipment",
     "fermenter-accessories"),
    ("Otočné Koliesko Conicus Pro uzamykateľné", "Spojovací materiál", "equipment", "fermenter-accessories"),
    ("Fermentačný tank CKT Conicus Pro 55l", "Varenie piva > Kvasenie a ležanie > Kvasné nádoby", "equipment",
     "fermenters"),
    # ... while a brewing system's jacket or chiller stays the system's.
    ("Izolačný plášť Brewzilla 65L GEN.4", "Varenie piva > Minipivovary > Príslušenstvo", "equipment",
     "brewing-accessories"),
    ("ŠPIRÁLOVÝ CHLADIČ Brewzilla", None, "equipment", "wort-chilling"),
])
def test_classify(name, path, coarse, expected):
    result = tx.classify(name, path, coarse)
    assert result.subcategory == expected
    assert result.category == tx.SUBCATEGORY_PARENT[expected]


def test_classify_says_what_decided():
    assert tx.classify("Citra", "Varenie piva > Chmeľ", "hop").source == "path"
    assert tx.classify("Chemipro OXI", "Sanitácia", "equipment").source == "name"
    assert tx.classify("Something", None, "hop").source == "coarse"
    assert tx.classify("Something", None, None).source == "none"


# ----------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------


@pytest.mark.parametrize("name, expected, absent", [
    ("Tesnenie silikónové Tri Clamp 50,5mm (1,5″)", {"tri-clamp", "tc-1.5", "silicone"}, {"tc-2"}),
    ("1,5″ Tri-Clamp Nastaviteľný Tlakový A Vákuový ventil 0-3 Bar", {"tri-clamp", "tc-1.5", "pressure"}, set()),
    ("Klapkový škrtiaci ventil Tri-Clamp 64mm (2″) NEREZ", {"tc-2", "stainless"}, {"tc-1.5"}),
    ("Nerezová redukcia TRI-CLAMP nízka 50,5 na 119mm (1,5″- 4″)", {"tc-1.5", "tc-4"}, set()),
    ("Nerezová spojka CLAMP F1/2 64mm (2″)", {"tc-2", "inch-1/2"}, {"tc-1.5"}),
    ("„O\" KRÚŽOK PIN / BALL LOCK – Uzáver kyvety", {"ball-lock", "pin-lock"}, set()),
    ("NARÁŽAČ BALL LOCK NC 7/16 – PLYN NEREZ", {"ball-lock", "mfl", "gas-side", "stainless"}, {"liquid-side"}),
    ("Naražač Ball Lock – NÁPOJ 8mm duotight Čierny a Žltý",
     {"ball-lock", "duotight", "line-8mm", "liquid-side"}, set()),
    ("NARÁŽAČ PLOCHÝ (A-TYPE)", {"keg-a"}, {"keg-s", "keg-m"}),
    ("NARÁŽAČ KORB – Bajonet (S type)", {"keg-s"}, {"keg-a"}),
    ("NARÁŽAČ KOMBI (M-TYPE) Pozor nie je UNIVERZÁLNY!!", {"keg-m"}, set()),
    ("MiniKEG 5l s výčapným kohútom", {"mini-keg"}, set()),
    ("SPOJKA NA NARÁŽAČ F5/8X12,7MM AFAB0708F", {"inch-5/8", "line-12.7mm"}, {"line-8mm"}),
    ("HADICA 9,5mm nápojová EVA barriere", {"line-9.5mm"}, set()),
    ("Silikónová hadica 13X16MM", {"line-13mm", "silicone"}, {"line-16mm"}),
    ("REDUKČNÝ VENTIL MK4 CO2 W21,8", {"co2", "w21.8"}, set()),
    ("Redukcia flaša G3/4 x W24,32 FM mosadz", {"g3/4", "w24.32"}, {"inch-3/4"}),
    ("Adaptér na plnenie Sodastream Tr21 x W21,8 MOSADZ", {"tr21", "w21.8", "sodastream"}, set()),
    ("Výčapná sada kohút B-1 US&GB 1-1/8″ -18UNF s narážačom Ball Lock", {"unf-1-1/8", "ball-lock"}, set()),
    ("Ručný zátkovač stojanový 26mm", {"cap-26mm"}, set()),
    ("FERMZILLA – TLAKOVACIA SADA – Nerez", {"fermzilla", "pressure", "stainless"}, set()),
    ("Výčapný Kohút NUKATAP s Ball Lock", {"nukatap", "ball-lock"}, set()),
    ("Hadicová spona (svorka) pre hrnce AIO -14-18mm", set(), {"tri-clamp"}),
])
def test_extract_tags(name, expected, absent):
    tags = set(tx.extract_tags(name))
    assert expected <= tags, tags
    assert not (absent & tags), tags


def test_tags_are_sorted_known_and_unique():
    tags = tx.extract_tags("NARÁŽAČE BALL LOCK NC 7/16 – NÁPOJ a PLYN NEREZ")
    assert list(tags) == sorted(set(tags))
    assert all(t in tx.TAG_LABELS for t in tags)


def test_keg_coupler_words_need_a_keg_context():
    # "Plochý" is also a flat seal; without a keg word it says nothing.
    assert "keg-a" not in tx.extract_tags("Tesnenie plochý 3/4")


# ----------------------------------------------------------------------
# The tree with counts
# ----------------------------------------------------------------------


def test_tree_with_counts_keeps_empty_branches_out():
    tree = tx.tree_with_counts({"hops": 3, "malts": 2, "kegs": 1}, {"ball-lock": 4, "tc-1.5": 0})
    assert [c["key"] for c in tree["categories"]] == ["ingredients", "kegging"]
    ingredients = tree["categories"][0]
    assert ingredients["count"] == 5
    assert [s["key"] for s in ingredients["subcategories"]] == ["malts", "hops"]
    assert tree["tags"] == [{"key": "ball-lock", "label": "Ball lock", "count": 4}]
    assert tree["version"] == tx.CLASSIFIER_VERSION
