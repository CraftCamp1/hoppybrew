"""Demo data: a clearly fake brewery to look around in (release phase 3).

``python -m seeds demo`` fills a database with it; ``python -m seeds demo
--remove`` deletes exactly what it made. With ``HOPPYBREW_DEMO_DATA=true`` the
app also seeds it on startup when the database has no recipes at all, and
only once per database: seeding records a marker in the database
(``modules/install_state.DEMO_SEEDED``) that ``--remove`` leaves in place, so
a restart after removing the demo does not bring it back, with or without
the variable. Off by default: an install that never set the variable never
gets a demo row.

What it makes (every name is made up; the shop is on example.com):

* two users, ``demo-brewer`` and ``demo-viewer``, with passwords from
  ``HOPPYBREW_DEMO_BREWER_PASSWORD`` / ``HOPPYBREW_DEMO_VIEWER_PASSWORD`` or,
  when unset, random ones printed once;
* a small self-written style table (``seeds/demo_styles.py``);
* the ten textbook recipes, three equipment and four water profiles of
  ``seed_data.py``, on the migrated schema;
* six beer batches, one in every phase (planning, brew day, fermenting with a
  plan, conditioning in kegs, conditioning in bottles, complete with three
  tastings), dated relative to today so the demo always looks current;
* one cider recipe and one cider batch (docs/beverage-types.md), so the
  lists and the dashboard show two kinds of drink: juice, sugar and yeast
  nutrient, a must treated with Campden, readings by hand, stabilised with
  sorbate and Campden, back-sweetened with juice and conditioning in a keg.
  Its steps are recorded through the code the batch page uses
  (``modules/batch_steps.record_step``);
* a demo iSpindel on the fermenting batch with a synthetic fermentation curve,
  written through the same code a real device's report goes through
  (``modules/device_ingest_service.build_reading``), calibration included;
* "Example Homebrew Shop" (``shop.example.com``, EUR) with fifteen products,
  a short price history and two past orders recorded through
  ``spending_service.import_order``, so Orders and Spending have content;
* a few stock items with purchases and use, through the stock-ledger service.

How a demo row is recognised (what ``--remove`` deletes): a ``[Demo] `` name
prefix on recipes, batches, profiles, devices and stock items; the guideline
source ``DEMO``; the shop by its ``shop.example.com`` address; the two demo
usernames. Nothing else is touched (the seeded-once marker stays, on purpose).
"""

from __future__ import annotations

import argparse
import copy
import math
import os
import random
import secrets
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Dict, List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.users import UserRole
from modules import install_state

DEMO_PREFIX = "[Demo] "
DEMO_FLAG_ENV = "HOPPYBREW_DEMO_DATA"
SHOP_NAME = "Example Homebrew Shop"
SHOP_URL = "https://shop.example.com"
STYLE_SOURCE_NAME = "[Demo] HoppyBrew basic styles"
STYLE_SOURCE_ABBREVIATION = "DEMO"
DEVICE_NAME = DEMO_PREFIX + "iSpindel"
BREWER_NAME = "Demo Brewer"

# The demo cider. Its ingredient names are the starter library's
# (``seeds/starter_library_data.py``), so a real install finds them again.
CIDER_NAME = "Medium Apple Cider"
CIDER_RECIPE = {
    "name": CIDER_NAME,
    "version": 1,
    "beverage_type": "cider",
    "batch_size": 20.0,
    "notes": (
        "Fresh-pressed juice with a little sugar, fermented dry and cool, then "
        "stabilised and sweetened with a splash of the same juice."
    ),
    "fermentables": [
        {
            "name": "Apple juice (fresh pressed)", "type": "Juice", "amount": 20.0,
            "amount_is_weight": False, "potential": 1.050,
            "pasteurised": False, "has_preservatives": False,
        },
        {"name": "Table sugar (sucrose)", "type": "Sugar", "amount": 0.25, "yield_": 100.0},
    ],
    "miscs": [
        # (name, type, use, grams)
        ("Campden (potassium metabisulphite, E224)", "Stabiliser", "Must", 2.0),
        ("Pectic enzyme", "Enzyme", "Must", 2.0),
        ("Yeast nutrient (for juice)", "Nutrient", "Must", 5.0),
        ("Potassium sorbate (E202)", "Stabiliser", "Stabilise", 4.0),
        ("Campden (potassium metabisulphite, E224)", "Stabiliser", "Stabilise", 2.0),
    ],
    "yeasts": [
        {
            "name": "Wine / cider", "type": "Wine", "form": "Dry",
            "min_temperature": 12.0, "max_temperature": 30.0,
            "attenuation": 95.0, "amount": 5.0, "amount_is_weight": True,
        },
    ],
}
# The cider batch, in days after its must day. It was made 27 days ago.
_CIDER_MUST_DAYS_AGO = 27
_CIDER_PITCH_HOURS = 25  # the day of waiting after the Campden, and an hour
_CIDER_STABILISE_DAY = 18
_CIDER_SWEETEN_DAY = 20
_CIDER_KEG_DAY = 21
_CIDER_OG = 1.054
_CIDER_DRY = 1.000  # the gravity before sweetening
_CIDER_SWEET = 1.004  # and after: 1.5 L of juice at 1.050 into 18 L
_CIDER_RACKED_L = 18.0
_CIDER_SWEETENER_L = 1.5
# Readings by hand while it fermented: days after the pitch, SG, C, pH.
# No pressure: it fermented under an airlock.
_CIDER_READINGS = (
    (0.4, 1.054, 16.8, 3.6), (1.0, 1.052, 16.5, None), (2.0, 1.045, 16.9, None),
    (3.0, 1.036, 17.2, 3.5), (4.0, 1.027, 17.0, None), (5.0, 1.019, 16.8, None),
    (6.0, 1.012, 16.6, None), (8.0, 1.005, 16.4, 3.4), (10.0, 1.001, 16.2, None),
    (12.0, 1.000, 16.0, None), (15.0, 1.000, 15.8, 3.4),
)
# In the keg since: days after kegging, C, regulator (bar).
_CIDER_KEG_READINGS = ((0.05, 4.0, 0.9), (1.0, 4.2, 0.9), (3.0, 4.0, 0.9))

BREWER_PASSWORD_ENV = "HOPPYBREW_DEMO_BREWER_PASSWORD"
VIEWER_PASSWORD_ENV = "HOPPYBREW_DEMO_VIEWER_PASSWORD"

# (username, role, env var holding its password)
DEMO_USERS = (
    ("demo-brewer", UserRole.brewer, BREWER_PASSWORD_ENV),
    ("demo-viewer", UserRole.viewer, VIEWER_PASSWORD_ENV),
)

# (name, category, package size, unit, price EUR, two older prices)
SHOP_PRODUCTS = [
    ("Pilsner malt 5 kg", "fermentable", "5", "kg", "9.90", ("10.50", "9.90")),
    ("Pale ale malt 5 kg", "fermentable", "5", "kg", "10.40", ("10.40", "10.90")),
    ("Munich malt 1 kg", "fermentable", "1", "kg", "2.60", ("2.40", "2.50")),
    ("Wheat malt 1 kg", "fermentable", "1", "kg", "2.50", ("2.50", "2.50")),
    ("Caramel malt 120 EBC 1 kg", "fermentable", "1", "kg", "2.90", ("2.70", "2.90")),
    ("Roasted barley 500 g", "fermentable", "500", "g", "1.80", ("1.80", "1.70")),
    ("Cascade pellets 100 g", "hop", "100", "g", "4.20", ("3.90", "4.20")),
    ("Centennial pellets 100 g", "hop", "100", "g", "5.10", ("5.10", "5.40")),
    ("Saaz pellets 100 g", "hop", "100", "g", "4.60", ("4.60", "4.60")),
    ("Citra pellets 100 g", "hop", "100", "g", "7.90", ("7.50", "7.90")),
    ("Dry ale yeast 11 g", "yeast", "11", "g", "3.80", ("3.60", "3.80")),
    ("Dry lager yeast 11 g", "yeast", "11", "g", "4.90", ("4.90", "5.20")),
    ("Wheat beer yeast 11 g", "yeast", "11", "g", "4.10", ("4.10", "4.10")),
    ("Whirlfloc tablets x10", "misc", "10", "piece", "2.20", ("2.20", "2.40")),
    ("Crown caps x200", "packaging", "200", "piece", "3.50", ("3.20", "3.50")),
]

# (name, category, unit, purchased, used, unit cost, location)
STOCK_ITEMS = [
    ("Pilsner malt", "fermentable", "kg", 10.0, 4.5, 1.98, "Pantry"),
    ("Pale ale malt", "fermentable", "kg", 5.0, 4.6, 2.08, "Pantry"),
    ("Cascade", "hop", "g", 200.0, 80.0, 0.042, "Freezer"),
    ("Saaz", "hop", "g", 100.0, 0.0, 0.046, "Freezer"),
    ("Dry ale yeast", "yeast", "pkg", 4.0, 1.0, 3.80, "Fridge"),
    ("Crown caps", "consumable", "piece", 200.0, 46.0, 0.0175, "Shelf"),
]


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------


def run(session: Session, *args: str) -> str:
    """``python -m seeds demo [--remove]``: the registry's entry point."""
    parser = argparse.ArgumentParser(prog="python -m seeds demo")
    parser.add_argument(
        "--remove", action="store_true", help="delete the demo data, and only it"
    )
    options = parser.parse_args(list(args))
    if options.remove:
        removed = remove_demo(session)
        return "removed " + _summary(removed)
    if demo_present(session):
        return "demo data is already there; remove it first with --remove"
    made = seed_demo(session, announce=print)
    return "seeded " + _summary(made)


def demo_flag_on() -> bool:
    return os.getenv(DEMO_FLAG_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def seed_on_first_boot(db: Session, logger=None) -> Optional[Dict[str, int]]:
    """Startup hook: seed when ``HOPPYBREW_DEMO_DATA`` is on and there are no recipes.

    At most once per database: once the demo has been seeded here (the
    install-state marker), a later start does nothing, even after
    ``--remove`` emptied the database again. Returns what was made, or None
    when nothing was done. The passwords of the demo users are written to
    stderr (the container output), never to the log file the Activity Log
    shows.
    """
    if not demo_flag_on():
        return None
    if install_state.get_marker(db, install_state.DEMO_SEEDED) is None and demo_present(db):
        # Seeded before the marker existed (2.0.0) and still there: record it
        # now, so removing it later does not bring it back on the next start.
        install_state.set_marker(db, install_state.DEMO_SEEDED)
        db.commit()
    seeded_at = install_state.get_marker(db, install_state.DEMO_SEEDED)
    if seeded_at is not None:
        if logger:
            logger.info(
                "%s is set, but the demo data was already seeded on this database "
                "(%s); it is seeded only once. You can set %s=false.",
                DEMO_FLAG_ENV,
                seeded_at,
                DEMO_FLAG_ENV,
            )
        return None
    if db.query(models.Recipes.id).first() is not None:
        if logger:
            logger.info("%s is set but the database has recipes; no demo data", DEMO_FLAG_ENV)
        return None
    made = seed_demo(db, announce=lambda text: print(text, file=sys.stderr, flush=True))
    if logger:
        logger.info(
            "Demo data seeded (%s). Remove it with: python -m seeds demo --remove",
            _summary(made),
        )
    return made


def demo_present(db: Session) -> bool:
    return (
        db.query(models.Recipes.id)
        .filter(models.Recipes.name.startswith(DEMO_PREFIX))
        .first()
        is not None
        or _shop(db) is not None
    )


# ---------------------------------------------------------------------------
# seeding
# ---------------------------------------------------------------------------


def seed_demo(
    db: Session,
    *,
    now: Optional[datetime] = None,
    announce: Callable[[str], None] = print,
) -> Dict[str, int]:
    """Make the whole demo set and commit it. Returns counts by kind."""
    now = now or datetime.now(timezone.utc)
    today = now.date()
    rng = random.Random(20261213)  # the same curve on every run

    users = _seed_users(db, announce)
    brewer = users["demo-brewer"]
    styles = _seed_styles(db)
    equipment, waters = _seed_profiles(db)
    recipes = _seed_recipes(db, styles, owner_id=brewer.id)
    ferm_profile = _seed_fermentation_profile(db, owner_id=brewer.id)
    batches = _seed_batches(
        db, recipes, equipment, waters, ferm_profile, brewer.id, now
    )
    readings = _seed_ispindel(db, batches["fermenting"], now, rng)
    _seed_conditioning_readings(db, batches, now)
    # After the beers, which it leaves as they are: one recipe and one batch
    # of another drink.
    recipes[CIDER_NAME], batches["cider"] = _seed_cider(db, styles, brewer.id, now)
    shop, products = _seed_shop(db, now)
    orders = _seed_orders(db, shop, today)
    stock = _seed_stock(db, shop, now)
    # Seeded once: the startup hook never seeds this database again, even
    # after --remove, which keeps this marker (modules/install_state.py).
    install_state.set_marker(db, install_state.DEMO_SEEDED)
    db.commit()
    return {
        "users": len(users),
        "styles": len(styles),
        "recipes": len(recipes),
        "equipment profiles": len(equipment),
        "water profiles": len(waters),
        "batches": len(batches),
        "readings": readings,
        "products": len(products),
        "orders": orders,
        "stock items": stock,
    }


def _password_for(env_var: str) -> tuple:
    configured = os.getenv(env_var, "").strip()
    if configured:
        return configured, False
    return secrets.token_urlsafe(12), True


def _seed_users(db: Session, announce) -> Dict[str, "models.Users"]:
    from auth import get_password_hash

    made = {}
    shown = []
    for username, role, env_var in DEMO_USERS:
        user = db.query(models.Users).filter(models.Users.username == username).first()
        if user is None:
            password, generated = _password_for(env_var)
            user = models.Users(
                username=username,
                email=f"{username}@example.com",
                first_name="Demo",
                last_name=role.value.capitalize(),
                hashed_password=get_password_hash(password),
                role=role,
                is_active=True,
            )
            db.add(user)
            shown.append((username, role.value, password if generated else None, env_var))
        made[username] = user
    db.flush()
    if shown:
        rule = "=" * 72
        lines = [rule, "  HoppyBrew demo data: sign in as one of these demo users."]
        for username, role, password, env_var in shown:
            if password:
                lines.append(f"    {username:<12} ({role})  password: {password}")
            else:
                lines.append(f"    {username:<12} ({role})  password: from {env_var}")
        lines += [
            "  Generated passwords are shown ONCE. Remove all demo data with",
            "  python -m seeds demo --remove",
            rule,
        ]
        announce("\n".join(lines))
    return made


def _seed_styles(db: Session) -> Dict[str, "models.BeerStyle"]:
    from seeds.demo_styles import DEMO_CIDER_STYLES, DEMO_STYLES

    source = models.StyleGuidelineSource(
        name=STYLE_SOURCE_NAME,
        abbreviation=STYLE_SOURCE_ABBREVIATION,
        description=(
            "A small style table written for the HoppyBrew demo. Load the full "
            "guidelines with the BA/WBC refresh on the Styles page."
        ),
        is_active=True,
    )
    db.add(source)
    db.flush()
    made = {}
    for name, family, og, fg, abv, ibu, ebc, description in DEMO_STYLES:
        style = models.BeerStyle(
            guideline_source_id=source.id,
            name=name,
            subcategory=family,
            og_min=Decimal(str(og[0])), og_max=Decimal(str(og[1])),
            fg_min=Decimal(str(fg[0])), fg_max=Decimal(str(fg[1])),
            abv_min=Decimal(str(abv[0])), abv_max=Decimal(str(abv[1])),
            ibu_min=Decimal(ibu[0]), ibu_max=Decimal(ibu[1]),
            color_min_ebc=Decimal(ebc[0]), color_max_ebc=Decimal(ebc[1]),
            color_min_srm=Decimal(str(round(ebc[0] / 1.97, 1))),
            color_max_srm=Decimal(str(round(ebc[1] / 1.97, 1))),
            description=description,
            is_custom=True,
        )
        db.add(style)
        made[name] = style
    for name, family, og, fg, abv, description in DEMO_CIDER_STYLES:
        style = models.BeerStyle(
            guideline_source_id=source.id,
            name=name,
            beverage_type="cider",
            subcategory=family,
            og_min=Decimal(str(og[0])), og_max=Decimal(str(og[1])),
            fg_min=Decimal(str(fg[0])), fg_max=Decimal(str(fg[1])),
            abv_min=Decimal(str(abv[0])), abv_max=Decimal(str(abv[1])),
            description=description,
            is_custom=True,
        )
        db.add(style)
        made[name] = style
    db.flush()
    return made


def _seed_profiles(db: Session):
    from seed_data import EQUIPMENT_PROFILES, WATER_PROFILES

    equipment = []
    for data in copy.deepcopy(EQUIPMENT_PROFILES):
        data["name"] = DEMO_PREFIX + data["name"]
        row = models.EquipmentProfiles(**data)
        db.add(row)
        equipment.append(row)
    waters = []
    for data in copy.deepcopy(WATER_PROFILES):
        data["name"] = DEMO_PREFIX + data["name"]
        row = models.WaterProfiles(**data)
        db.add(row)
        waters.append(row)
    db.flush()
    return equipment, waters


def _seed_recipes(db: Session, styles, owner_id: int) -> Dict[str, "models.Recipes"]:
    from seed_data import RECIPES
    from seeds.demo_styles import RECIPE_STYLE

    made = {}
    for data in copy.deepcopy(RECIPES):
        base_name = data["name"]
        fermentables = data.pop("fermentables", [])
        hops = data.pop("hops", [])
        yeasts = data.pop("yeasts", [])
        miscs = data.pop("miscs", [])
        data["name"] = DEMO_PREFIX + base_name
        data["brewer"] = BREWER_NAME
        style = styles.get(RECIPE_STYLE.get(base_name, ""))
        recipe = models.Recipes(
            **data, owner_id=owner_id, style_id=style.id if style else None
        )
        db.add(recipe)
        db.flush()
        for row in fermentables:
            db.add(models.RecipeFermentable(recipe_id=recipe.id, **row))
        for row in hops:
            db.add(models.RecipeHop(recipe_id=recipe.id, **row))
        for row in yeasts:
            db.add(models.RecipeYeast(recipe_id=recipe.id, **row))
        for row in miscs:
            db.add(models.RecipeMisc(recipe_id=recipe.id, **row))
        made[base_name] = recipe
    db.flush()
    for recipe in made.values():
        db.refresh(recipe)
    return made


def _seed_fermentation_profile(db: Session, owner_id: int) -> "models.FermentationProfiles":
    profile = models.FermentationProfiles(
        name=DEMO_PREFIX + "Clean ale, 19 then 21 °C",
        description="Demo plan: primary at 19 °C, a warm finish, then a cold crash.",
        is_pressurized=False,
        is_template=False,
        owner_id=owner_id,
    )
    db.add(profile)
    db.flush()
    for order, (name, step_type, temp, days, ramp) in enumerate(
        (
            ("Primary", "primary", 19, 5, 0),
            ("Warm finish", "conditioning", 21, 3, 1),
            ("Cold crash", "cold_crash", 3, 2, 2),
        ),
        start=1,
    ):
        db.add(
            models.FermentationSteps(
                fermentation_profile_id=profile.id,
                step_order=order,
                name=name,
                step_type=step_type,
                temperature=Decimal(temp),
                duration_days=days,
                ramp_days=ramp,
            )
        )
    db.flush()
    return profile


# When each phase starts, in days after the brew day (planning: before it).
_PLANNED_DAYS_BEFORE_BREW = 7
_PITCH_HOURS_AFTER_BREW = 5
# Conditioning starts on the packaging day: kegged or bottled, the beer
# conditions in the keg or the bottle (2.3.0).
_CONDITIONING_DAY = 14
_COMPLETE_DAY = 35
_PHASES = ("planning", "brewing", "fermenting", "conditioning", "complete")


def _seed_batches(db, recipes, equipment, waters, ferm_profile, owner_id, now):
    """One batch in every phase, dated relative to ``now``.

    Every batch gets a timeline that runs forwards: created (planning) a week
    before its brew day, pitched a few hours after it, then kegged or bottled
    into conditioning and complete on fixed days after the brew, as far as
    its phase.
    The status history says the same, so the workflow strip reads left to
    right in date order.
    """
    from Database.Schemas.batches import BatchCreate
    from Database.enums import BatchStatus
    from modules import batch_service
    from modules.inventory_service import parse_numeric_value

    def at(days_ago: float) -> datetime:
        return now - timedelta(days=days_ago)

    plan = [
        # key, recipe, status, brew date (days ago), number, packaged into
        ("planning", "German Pilsner", BatchStatus.PLANNING, -7, 1, None),
        ("brewing", "Hefeweizen", BatchStatus.BREWING, 0, 1, None),
        ("fermenting", "American IPA", BatchStatus.FERMENTING, 4, 2, None),
        ("conditioning", "Irish Dry Stout", BatchStatus.CONDITIONING, 18, 1, "keg"),
        ("bottled", "English Bitter", BatchStatus.CONDITIONING, 30, 1, "bottles"),
        ("complete", "American Pale Ale", BatchStatus.COMPLETE, 70, 1, "bottles"),
    ]
    made = {}
    for key, recipe_name, status, days_ago, number, package in plan:
        recipe = recipes[recipe_name]
        brewed = at(days_ago)
        # The phases this batch has been through, with when each began. The
        # planning batch was planned three days ago for a brew day next week.
        starts = {
            "planning": min(brewed - timedelta(days=_PLANNED_DAYS_BEFORE_BREW),
                            now - timedelta(days=3)),
            "brewing": brewed,
            "fermenting": brewed + timedelta(hours=_PITCH_HOURS_AFTER_BREW),
            "conditioning": brewed + timedelta(days=_CONDITIONING_DAY),
            "complete": brewed + timedelta(days=_COMPLETE_DAY),
        }
        reached = _PHASES[: _PHASES.index(status.value) + 1]
        request = BatchCreate(
            recipe_id=recipe.id,
            batch_name=f"{DEMO_PREFIX}{recipe_name} #{number}",
            batch_number=number,
            batch_size=recipe.batch_size or 20.0,
            brewer=BREWER_NAME,
            brew_date=brewed,
            status=status,
            equipment_id=equipment[0].id,
            water_profile_id=waters[1].id,
            fermentation_profile_id=ferm_profile.id if key == "fermenting" else None,
        )
        batch = batch_service.create_batch(
            db, request, owner_id, parse_numeric=parse_numeric_value
        )
        batch.created_at = starts["planning"]
        _write_history(db, batch, [(phase, starts[phase]) for phase in reached])
        og, fg = recipe.og or 1.050, recipe.fg or 1.010
        if "fermenting" in reached:
            batch.fermentation_started_at = starts["fermenting"]
            batch.measured_og = og
        if "conditioning" in reached:
            packaged = starts["conditioning"].date()
            batch.measured_fg = fg
            batch.measured_abv = round((og - fg) * 131.25, 1)
            batch.conditioning_start_date = packaged
            batch.packaging_date = packaged
            batch.package_type = package
            batch.packaged_volume_l = 18.5
            if package == "keg":
                # One temperature for a kegged beer: the keg's.
                batch.conditioning_temp_c = 4.0
                batch.carbonation_method = "forced"
                batch.target_co2_volumes = 2.0
                batch.carb_pressure_psi = 9.0
                batch.carb_temp_c = 4.0
                batch.ready_to_drink_date = packaged + timedelta(days=7)
                # Two kegs, not equally full: the 18.5 L is their sum, and
                # the conditioning page follows each at its own rate.
                batch.kegs = [
                    models.BatchKeg(position=1, size_l=19.0, volume_l=12.5),
                    models.BatchKeg(
                        position=2, label="Small keg", size_l=9.5, volume_l=6.0
                    ),
                ]
            else:
                batch.conditioning_temp_c = 20.0
                batch.carbonation_method = "priming"
                batch.target_co2_volumes = 2.3
                batch.priming_sugar_type = "table"
                batch.priming_sugar_g = 110.0
                batch.priming_temp_c = 18.0
                batch.ready_to_drink_date = packaged + timedelta(days=14)
        if key == "complete":
            _seed_tastings(db, batch, owner_id, at)
        made[key] = batch
    db.flush()
    return made


def _seed_tastings(db: Session, batch, user_id: int, at) -> None:
    """The same beer three times: too young, better, and as it should be."""
    from modules import tasting_service

    for days_ago, rating, notes, flavours in (
        (42, 61, "Too young. Apple in the smell, and not much fizz yet.",
         (("green-apple", 2), ("yeasty", 2), ("orange", 1))),
        (28, 78, "The apple is nearly gone and the hops come through.",
         (("orange", 3), ("green-apple", 1), ("biscuit", 1))),
        (7, 86, "Bright orange-peel hop aroma, clean biscuit malt, crisp finish. "
                "Would dry-hop a little more next time.",
         (("orange", 2), ("biscuit", 2), ("crisp", None))),
    ):
        tasting_service.add(db, batch, {
            "tasted_at": at(days_ago),
            "rating": rating,
            "notes": notes,
            "flavours": [{"key": key, "strength": strength} for key, strength in flavours],
        }, user_id)


def _seed_cider(db: Session, styles, owner_id: int, now: datetime):
    """The demo cider: one recipe, and one batch of it conditioning in a keg.

    The must was made 27 days ago from fresh-pressed juice, treated with
    Campden and pitched a day later; it fermented dry under an airlock
    (readings by hand, none of pressure), was stabilised with sorbate and
    Campden, sweetened two days later with a little of the same juice and
    kegged the day after. So the batch shows every cider step with its record,
    the fermented and the final ABV, and no re-fermentation warning.

    The steps go through ``batch_steps.record_step``, which also writes their
    timeline notes and the tasks of the two waits; both waits are long over,
    so their tasks are ticked off.
    """
    from Database.Schemas.batches import BatchCreate
    from Database.enums import BatchStatus
    from modules import batch_service, batch_steps, must, recipe_service
    from modules.inventory_service import parse_numeric_value
    from seeds.demo_styles import RECIPE_STYLE

    # -- the recipe ---------------------------------------------------------
    data = copy.deepcopy(CIDER_RECIPE)
    fermentables = data.pop("fermentables")
    miscs = data.pop("miscs")
    yeasts = data.pop("yeasts")
    style = styles.get(RECIPE_STYLE.get(CIDER_NAME, ""))
    data["name"] = DEMO_PREFIX + CIDER_NAME
    recipe = models.Recipes(
        **data, brewer=BREWER_NAME, owner_id=owner_id,
        style_id=style.id if style else None,
    )
    db.add(recipe)
    db.flush()
    for row in fermentables:
        db.add(models.RecipeFermentable(recipe_id=recipe.id, **row))
    for name, kind, use, grams in miscs:
        db.add(models.RecipeMisc(
            recipe_id=recipe.id, name=name, type=kind, use=use, amount=grams,
            amount_is_weight=True, display_amount=f"{grams:g} g",
        ))
    for row in yeasts:
        db.add(models.RecipeYeast(recipe_id=recipe.id, **row))
    db.flush()
    db.refresh(recipe)
    # OG, FG and ABV from the must, by the code the recipe editor uses.
    recipe_service.refresh_estimates(recipe)
    db.flush()

    # -- its fermentation plan: cool, no pressure ------------------------------
    profile = models.FermentationProfiles(
        name=DEMO_PREFIX + "Cool cider, 16 then 14 °C",
        description="Demo plan: a slow, cool primary, then a week to clear.",
        is_pressurized=False,
        is_template=False,
        owner_id=owner_id,
    )
    db.add(profile)
    db.flush()
    for order, (name, step_type, temp, days, ramp) in enumerate(
        (("Primary", "primary", 16, 14, 0), ("Clearing", "conditioning", 14, 6, 1)),
        start=1,
    ):
        db.add(models.FermentationSteps(
            fermentation_profile_id=profile.id, step_order=order, name=name,
            step_type=step_type, temperature=Decimal(temp), duration_days=days,
            ramp_days=ramp,
        ))

    # -- the batch -------------------------------------------------------------
    must_day = now - timedelta(days=_CIDER_MUST_DAYS_AGO)
    pitched = must_day + timedelta(hours=_CIDER_PITCH_HOURS)
    stabilised = must_day + timedelta(days=_CIDER_STABILISE_DAY)
    sweetened = must_day + timedelta(days=_CIDER_SWEETEN_DAY)
    kegged = must_day + timedelta(days=_CIDER_KEG_DAY)
    batch = batch_service.create_batch(
        db,
        BatchCreate(
            recipe_id=recipe.id,
            batch_name=f"{DEMO_PREFIX}{CIDER_NAME} #1",
            batch_number=1,
            batch_size=recipe.batch_size,
            brewer=BREWER_NAME,
            brew_date=must_day,
            status=BatchStatus.CONDITIONING,
            fermentation_profile_id=profile.id,
        ),
        owner_id,
        parse_numeric=parse_numeric_value,
    )
    batch.created_at = must_day - timedelta(days=_PLANNED_DAYS_BEFORE_BREW)
    _write_history(db, batch, [
        ("planning", batch.created_at),
        ("brewing", must_day),
        ("fermenting", pitched),
        ("conditioning", kegged),
    ])
    batch.fermenter_volume_l = 20.0
    batch.measured_og = _CIDER_OG
    batch.fermentation_started_at = pitched

    # What went in at back-sweetening is a row of the batch with that stage.
    db.add(models.InventoryFermentable(
        batch_id=batch.id, name="Apple juice (fresh pressed)", type="Juice",
        amount=_CIDER_SWEETENER_L, amount_is_weight=False, potential=1.050,
        pasteurised=False, has_preservatives=False, stage=must.BACK_SWEETEN_STAGE,
    ))
    db.flush()

    for key, values in (
        ("prepare_must", {"done_at": must_day}),
        ("treat_must", {"done_at": must_day + timedelta(minutes=40), "wait_hours": 24.0}),
        ("pitch", {"done_at": pitched}),
        ("stabilise", {
            "done_at": stabilised, "wait_hours": 24.0, "gravity_before": _CIDER_DRY,
        }),
        ("back_sweeten", {
            "done_at": sweetened, "volume_before_l": _CIDER_RACKED_L,
            "gravity_before": _CIDER_DRY, "gravity_after": _CIDER_SWEET,
        }),
    ):
        step, _ = batch_steps.record_step(db, batch, key, values)
        if step.task is not None:
            step.task.completed_at = batch_steps.wait_until(step)

    for days, gravity, temperature, ph in _CIDER_READINGS:
        db.add(models.FermentationReadings(
            batch_id=batch.id, timestamp=pitched + timedelta(days=days),
            gravity=gravity, temperature=temperature, ph=ph, source="manual",
        ))
    # One more after the sweetener went in: the gravity it left, and holding.
    db.add(models.FermentationReadings(
        batch_id=batch.id, timestamp=sweetened + timedelta(hours=20),
        gravity=_CIDER_SWEET, temperature=15.5, source="manual",
    ))

    # Kegged, one full keg on gas. The ABV is the final one: what fermentation
    # made, thinned by the juice (the figure the packaging save stores).
    packaged = kegged.date()
    batch.measured_fg = _CIDER_SWEET
    batch.measured_abv = round(
        must.final_abv(
            must.fermented_abv(_CIDER_OG, _CIDER_DRY), _CIDER_RACKED_L, _CIDER_SWEETENER_L
        ),
        2,
    )
    batch.conditioning_start_date = packaged
    batch.packaging_date = packaged
    batch.package_type = "keg"
    batch.packaged_volume_l = 19.0
    batch.conditioning_temp_c = 4.0
    batch.carbonation_method = "forced"
    batch.target_co2_volumes = 2.6
    batch.carb_pressure_psi = 13.0
    batch.carb_temp_c = 4.0
    batch.ready_to_drink_date = packaged + timedelta(days=7)
    batch.kegs = [models.BatchKeg(position=1, size_l=19.0, volume_l=19.0)]
    for days, temperature, pressure_bar in _CIDER_KEG_READINGS:
        db.add(models.FermentationReadings(
            batch_id=batch.id, timestamp=kegged + timedelta(days=days),
            temperature=temperature, pressure_bar=pressure_bar, source="manual",
        ))
    db.flush()
    return recipe, batch


def _write_history(db: Session, batch, steps) -> None:
    """Replace the one "created in this status, just now" row ``create_batch``
    wrote with the batch's whole path, one row per phase at its start."""
    db.flush()  # that row is still pending on a session without autoflush
    db.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch.id
    ).delete(synchronize_session=False)
    previous = None
    for phase, started in steps:
        db.add(models.BatchWorkflowHistory(
            batch_id=batch.id,
            from_status=previous,
            to_status=phase,
            changed_at=started,
            notes="Demo data",
        ))
        previous = phase


# What the brewer typed in on the conditioning page since packaging: days
# after it, the temperature (C) and, for the kegs, the regulator (bar).
_KEG_READINGS = ((0.05, 4.0, 0.62), (1.0, 4.2, 0.62), (3.0, 4.0, 0.62))
_BOTTLE_READINGS = ((0.05, 20.5, None), (5.0, 19.5, None), (11.0, 20.0, None))


def _seed_conditioning_readings(db: Session, batches, now: datetime) -> None:
    """A few readings by hand on the kegged and the bottled batch, so the
    conditioning page's trend has the kegs' and the bottles' own points."""
    for key, rows in (("conditioning", _KEG_READINGS), ("bottled", _BOTTLE_READINGS)):
        batch = batches[key]
        packaged = batch.brew_date + timedelta(days=_CONDITIONING_DAY)
        for days_after, temperature, pressure_bar in rows:
            moment = packaged + timedelta(days=days_after)
            if moment > now:
                continue
            db.add(
                models.FermentationReadings(
                    batch_id=batch.id,
                    timestamp=moment,
                    temperature=temperature,
                    pressure_bar=pressure_bar,
                    source="manual",
                )
            )
    db.flush()


def _logistic_sg(hours: float, og: float, fg: float) -> float:
    """A fermentation curve: slow start, steep middle, flat finish."""
    return fg + (og - fg) / (1 + math.exp((hours - 36.0) / 9.0))


# The demo device's calibration: tilt 25 deg in water, 70 deg in 1.060 wort.
# Its own polynomial reads 0.004 high, which the calibration corrects.
_CAL_POINTS = ((25.0, 1.000), (70.0, 1.060))


def _angle_for(sg: float) -> float:
    (a0, g0), (a1, g1) = _CAL_POINTS
    return a0 + (sg - g0) * (a1 - a0) / (g1 - g0)


def _seed_ispindel(db: Session, batch, now: datetime, rng: random.Random) -> int:
    """A demo iSpindel on ``batch``, with readings every 30 minutes since pitch."""
    from Database.Models.devices import DEVICE_TYPE_ISPINDEL
    from Database.Schemas.device_ingest import ISpindelReading
    from modules.device_ingest_service import build_reading
    from modules.ispindel_calibration import fit_points
    from utils.device_tokens import generate_token, hash_token

    device = models.Device(
        name=DEVICE_NAME,
        device_type=DEVICE_TYPE_ISPINDEL,
        description="Demo hydrometer with a made-up fermentation curve.",
        token_hash=hash_token(generate_token()),  # nobody knows this token
        token_set_at=now,
        batch_id=batch.id,
        configuration={"gravity_unit": "sg", "min_interval_seconds": 30},
        is_active=True,
    )
    device.calibration_data = {
        "fit": fit_points(
            [{"angle": a, "gravity_sg": g, "source": "demo"} for a, g in _CAL_POINTS],
            now=now,
        )
    }
    db.add(device)
    db.flush()
    started = batch.fermentation_started_at or now - timedelta(days=4)
    db.add(
        models.DeviceAssignment(
            device_id=device.id, batch_id=batch.id, assigned_at=started
        )
    )

    og, fg = batch.measured_og or 1.062, 1.012
    count = 0
    moment = started + timedelta(minutes=30)
    # Stop 10 minutes ago: the device looks alive, not quiet.
    while moment <= now - timedelta(minutes=10):
        hours = (moment - started).total_seconds() / 3600
        sg = _logistic_sg(hours, og, fg)
        temperature = 19.0 + 0.6 * math.sin(hours / 6.0) + rng.uniform(-0.15, 0.15)
        report = ISpindelReading(
            name="demo-ispindel",
            ID=424242,
            angle=round(_angle_for(sg) + rng.uniform(-0.05, 0.05), 3),
            temperature=round(temperature, 2),
            temp_units="C",
            battery=round(4.10 - hours * 0.0008, 3),
            gravity=round(sg + 0.004, 4),
            interval=1800,
            RSSI=-62 - rng.randint(0, 6),
        )
        db.add(build_reading(device, report, moment))
        count += 1
        last = moment
        moment += timedelta(minutes=30)
    if count:
        device.last_seen_at = last
    db.flush()
    return count


def _seed_shop(db: Session, now: datetime):
    from Database.Models.Suppliers.supplier import (
        ProductPriceHistory,
        ScrapingSupplier,
        SupplierProduct,
    )
    from modules.product_taxonomy_service import apply_taxonomy

    shop = ScrapingSupplier(
        name=SHOP_NAME,
        website_url=SHOP_URL,
        country_code="DE",
        currency="EUR",
        is_active=True,
        notes="A made-up shop for the HoppyBrew demo. It does not exist.",
    )
    db.add(shop)
    db.flush()
    products = []
    for index, (name, category, size, unit, price, history) in enumerate(SHOP_PRODUCTS):
        slug = name.lower().replace(" ", "-")
        product = SupplierProduct(
            supplier_id=shop.id,
            external_product_id=f"DEMO-{index + 1:03d}",
            product_url=f"{SHOP_URL}/products/{slug}",
            name=name,
            category=category,
            price=Decimal(price),
            currency="EUR",
            package_size=size,
            package_unit=unit,
            in_stock=index % 7 != 6,
            description="Demo product.",
        )
        # Every writer classifies its products (#711), so the demo shop
        # shows in the products page's category tree (#787).
        apply_taxonomy(product)
        db.add(product)
        db.flush()
        for months_ago, old in zip((4, 2), history):
            db.add(
                ProductPriceHistory(
                    product_id=product.id,
                    price=Decimal(old),
                    currency="EUR",
                    recorded_at=now - timedelta(days=30 * months_ago),
                    source="import",
                    note="demo",
                )
            )
        db.add(
            ProductPriceHistory(
                product_id=product.id,
                price=Decimal(price),
                currency="EUR",
                recorded_at=now - timedelta(days=3),
                source="import",
                note="demo",
            )
        )
        products.append(product)
    db.flush()
    # Two things on the shopping list, so it is not empty either.
    from modules import stock_ledger_service

    for product, packs, reason in (
        (products[9], 2, "Dry hop for the next IPA"),
        (products[11], 1, "For the pilsner on the plan"),
    ):
        stock_ledger_service.add_product_to_shopping_list(
            db, product.id, quantity=packs, priority="normal", reason=reason
        )
    return shop, products


def _seed_orders(db: Session, shop, today: date) -> int:
    from Database.Schemas.stock_ledger import OrderImport
    from modules import spending_service

    orders = [
        {
            "order_ref": "DEMO-1001",
            "ordered_at": today - timedelta(days=75),
            "delivered_at": today - timedelta(days=72),
            "lines": [
                ("Pale ale malt 5 kg", 2, "10.90", "fermentable"),
                ("Cascade pellets 100 g", 2, "3.90", "hop"),
                ("Dry ale yeast 11 g", 3, "3.60", "yeast"),
                ("Shipping", 1, "5.90", "shipping"),
            ],
        },
        {
            "order_ref": "DEMO-1002",
            "ordered_at": today - timedelta(days=24),
            "delivered_at": today - timedelta(days=21),
            "lines": [
                ("Pilsner malt 5 kg", 2, "9.90", "fermentable"),
                ("Saaz pellets 100 g", 1, "4.60", "hop"),
                ("Crown caps x200", 1, "3.50", "packaging"),
                ("Whirlfloc tablets x10", 1, "2.20", "misc"),
                ("Shipping", 1, "5.90", "shipping"),
            ],
        },
    ]
    for order in orders:
        lines = []
        total = Decimal("0")
        for name, quantity, unit_price, category in order["lines"]:
            line_total = Decimal(unit_price) * quantity
            total += line_total
            lines.append(
                {
                    "name": name,
                    "quantity": quantity,
                    "unit": "piece",
                    "unit_price": Decimal(unit_price),
                    "line_total": line_total,
                    "category": category,
                }
            )
        spending_service.import_order(
            db,
            OrderImport(
                supplier_id=shop.id,
                order_ref=order["order_ref"],
                ordered_at=order["ordered_at"],
                delivered_at=order["delivered_at"],
                currency="EUR",
                vat_rate=Decimal("19"),
                prices_include_vat=True,
                total_gross=total,
                notes="Demo order.",
                lines=lines,
            ),
        )
    return len(orders)


def _seed_stock(db: Session, shop, now: datetime) -> int:
    from Database.Schemas.stock_ledger import (
        PurchaseTransaction,
        StockItemCreate,
        UsageTransaction,
    )
    from modules import stock_ledger_service

    for name, category, unit, bought, used, unit_cost, location in STOCK_ITEMS:
        item = stock_ledger_service.create_stock_item(
            db,
            StockItemCreate(
                name=DEMO_PREFIX + name,
                category=category,
                default_unit=unit,
                storage_location=location,
            ),
        )
        stock_ledger_service.record_purchase(
            db,
            PurchaseTransaction(
                stock_item_id=item.id,
                quantity=bought,
                unit=unit,
                unit_cost=unit_cost,
                supplier_id=shop.id,
                transaction_date=now - timedelta(days=21),
                notes="Demo purchase",
            ),
        )
        if used:
            usage = stock_ledger_service.record_usage(
                db,
                UsageTransaction(
                    stock_item_id=item.id,
                    quantity=used,
                    unit=unit,
                    notes="Demo use",
                ),
            )
            usage.transaction_date = now - timedelta(days=4)
    return len(STOCK_ITEMS)


# ---------------------------------------------------------------------------
# removal
# ---------------------------------------------------------------------------


def _shop(db: Session):
    from Database.Models.Suppliers.supplier import ScrapingSupplier

    return (
        db.query(ScrapingSupplier)
        .filter(ScrapingSupplier.website_url == SHOP_URL)
        .first()
    )


def remove_demo(db: Session) -> Dict[str, int]:
    """Delete every demo row, and nothing else. Returns counts by kind."""
    from Database.Models.Suppliers.supplier import (
        ProductPriceHistory,
        SupplierProduct,
        SupplierProductTag,
    )
    from modules import batch_service, journal_photos, journal_service

    removed: Dict[str, int] = {}

    # Devices first: their readings and assignment history.
    devices = db.query(models.Device).filter(models.Device.name.startswith(DEMO_PREFIX)).all()
    for device in devices:
        db.query(models.FermentationReadings).filter(
            models.FermentationReadings.device_id == device.id
        ).delete(synchronize_session=False)
        db.query(models.DeviceAssignment).filter(
            models.DeviceAssignment.device_id == device.id
        ).delete(synchronize_session=False)
        db.delete(device)
    removed["devices"] = len(devices)
    db.flush()

    # Batches through the service: it removes their copies and child rows.
    batch_ids = [
        b.id for b in db.query(models.Batches.id)
        .filter(models.Batches.batch_name.startswith(DEMO_PREFIX)).all()
    ]
    for batch_id in batch_ids:
        db.query(models.FermentationReadings).filter(
            models.FermentationReadings.batch_id == batch_id
        ).delete(synchronize_session=False)
        batch_service.delete_batch(db, batch_id)
    removed["batches"] = len(batch_ids)
    db.flush()

    recipes = (
        db.query(models.Recipes)
        .filter(models.Recipes.name.startswith(DEMO_PREFIX))
        .order_by(models.Recipes.is_batch.desc())
        .all()
    )
    for recipe in recipes:
        db.delete(recipe)
    removed["recipes"] = len([r for r in recipes if not r.is_batch])
    db.flush()

    for model, key in (
        (models.FermentationProfiles, "fermentation profiles"),
        (models.EquipmentProfiles, "equipment profiles"),
        (models.WaterProfiles, "water profiles"),
    ):
        rows = db.query(model).filter(model.name.startswith(DEMO_PREFIX)).all()
        for row in rows:
            db.delete(row)
        removed[key] = len(rows)
    db.flush()

    sources = (
        db.query(models.StyleGuidelineSource)
        .filter(models.StyleGuidelineSource.abbreviation == STYLE_SOURCE_ABBREVIATION)
        .filter(models.StyleGuidelineSource.name == STYLE_SOURCE_NAME)
        .all()
    )
    styles = 0
    for source in sources:
        style_ids = [
            s.id for s in db.query(models.BeerStyle.id)
            .filter(models.BeerStyle.guideline_source_id == source.id).all()
        ]
        if style_ids:
            # A brewer's own recipe that picked a demo style keeps its recipe.
            db.query(models.Recipes).filter(models.Recipes.style_id.in_(style_ids)).update(
                {models.Recipes.style_id: None}, synchronize_session=False
            )
            styles += db.query(models.BeerStyle).filter(
                models.BeerStyle.id.in_(style_ids)
            ).delete(synchronize_session=False)
        db.delete(source)
    removed["styles"] = styles
    db.flush()

    items = (
        db.query(models.StockItem)
        .filter(models.StockItem.name.startswith(DEMO_PREFIX))
        .all()
    )
    for item in items:
        db.query(models.StockTransaction).filter(
            models.StockTransaction.stock_item_id == item.id
        ).delete(synchronize_session=False)
        db.delete(item)
    removed["stock items"] = len(items)
    db.flush()

    shop = _shop(db)
    if shop is not None:
        product_ids = [
            p.id for p in db.query(SupplierProduct.id)
            .filter(SupplierProduct.supplier_id == shop.id).all()
        ]
        wanted = db.query(models.WantedItem).filter(
            models.WantedItem.ordered_from_supplier_id == shop.id
        )
        if product_ids:
            wanted = db.query(models.WantedItem).filter(
                (models.WantedItem.ordered_from_supplier_id == shop.id)
                | models.WantedItem.product_id.in_(product_ids)
            )
        wanted.delete(synchronize_session=False)
        if product_ids:
            db.query(ProductPriceHistory).filter(
                ProductPriceHistory.product_id.in_(product_ids)
            ).delete(synchronize_session=False)
            db.query(SupplierProductTag).filter(
                SupplierProductTag.product_id.in_(product_ids)
            ).delete(synchronize_session=False)
            db.query(SupplierProduct).filter(
                SupplierProduct.id.in_(product_ids)
            ).delete(synchronize_session=False)
        removed["products"] = len(product_ids)
        db.delete(shop)
    db.flush()

    usernames = [username for username, _, _ in DEMO_USERS]
    users = db.query(models.Users).filter(models.Users.username.in_(usernames)).all()
    photos: List[str] = []
    for user in users:
        photos += journal_service.forget_user(db, user.id)
        db.delete(user)
    removed["users"] = len(users)

    db.commit()
    journal_photos.remove(photos)
    return removed


def _summary(counts: Dict[str, int]) -> str:
    return ", ".join(f"{count} {kind}" for kind, count in counts.items() if count) or "nothing"


__all__: List[str] = [
    "DEMO_FLAG_ENV",
    "DEMO_PREFIX",
    "demo_present",
    "remove_demo",
    "run",
    "seed_demo",
    "seed_on_first_boot",
]
