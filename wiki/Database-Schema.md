# Database Schema

The HoppyBrew schema is intentionally normalized so recipes, batches, profiles, and inventory stay modular. SQLAlchemy models live under `services/backend/Database/Models`, while the outward-facing serializers are under `Database/Schemas`. Alembic migrations guard every schema change.

## Design Principles

1. **Domain isolation** – Ingredients, profiles, references, and operational data (batches/recipes) sit in their own tables to prevent accidental cascades.
2. **Metric-first data** – All persisted values use SI units (grams, liters, Celsius). Imperial conversions happen in the frontend.
3. **Reference data baked in** – water profiles, fermentation templates and a starter ingredient library come with the migrations, so a new install works straight away. Beer and cider styles are loaded from the Styles page.
4. **Audit friendliness** – `logs` and `questions` tables give historical context for brew sessions and troubleshooting.

## Core Entities

### Recipes & Batches

- **`recipes`** – Stores metadata, targets (ABV/IBU), linked fermentables/hops/yeast through association tables, and per-step notes.
- **`batches`** – Instances of recipes moving through the workflow states. Includes gravity/temperature readings and packaging data.
- **`beverage_type`** – On `recipes`, `batches` and `beer_styles`: `beer` or `cider`, default `beer`. A batch takes its recipe's. See [beverage types](../docs/beverage-types.md).
- **`batch_steps`** – A process step a batch has recorded as done, for a drink whose steps are data (a cider's must prepared, treated, pitched, stabilised, back-sweetened): when, an optional wait, and the gravities and volume measured around it.
- **`recipes.shared_source`** – JSON, only on a copy of a shared recipe (and on that copy's clones and brewed snapshots): the author, licence and address of the original, and the parts of it a recipe has no columns for, such as its mash and water. No request can write it. See [shared recipes](../docs/shared-recipes.md).
- **`recipes.made_from_recipe_id`** – The recipe this one was made from with Make it mine, or from an AI's change that was saved as a new recipe. `NULL` for any other recipe, and when the original is deleted.
- **`scraping_suppliers.delivery`** – JSON, `NULL` until somebody enters it: what the shop charges for a parcel, in its own currency (`tiers` with `up_to_kg` and `price`, `free_from`, `malt_max_kg`). See [Make it mine](../docs/make-it-mine.md).
- **`tastings`** – The dated tastings of a batch: `tasted_at` (`NULL` when not known), a rating from 1 to 100, notes, and `flavours`, JSON such as `[{"key": "soapy", "strength": 2}]` with strength 1 (hint), 2 (clear), 3 (strong) or null. The keys are in `Database/flavours.py`; what they mean is in the frontend. An unknown key is refused on write, and shown as it is on read. Deleted with the batch; `user_id` becomes `NULL` when the account is deleted. See [the flavour wheel](../docs/flavour-wheel.md). A row without a `batch_id` is an entry of the Tasting Journal, private to its `user_id` and deleted with the account. Only those have a `client_id` (a UUID made on the phone, unique), `drink_name`, `brewery`, `beverage_type`, `style`, `abv`, `ibu`, `hops`, `place`, `trip` and `drink_again` (`yes`, `maybe`, `no`). **Every query on `tastings` has to say which of the two it means.** See [the Tasting Journal](../docs/tasting-journal.md).
- **`tasting_photos`** – The photos of a journal entry: a `client_id`, what it shows (`kind`: `bottle`, `label`, `tap_list`, `other`), and the file under `UPLOAD_DIR` with its size. Deleted with the entry; the files go with them.
- **`batches.taste_notes`**, **`taste_rating`**, **`taste_flavours`** – A copy of the batch's latest tasting (`taste_flavours` has the keys only), kept by `modules/tasting_service.py`. Write a tasting, not these columns.
- **`batch_kegs`** – The kegs of a batch's packaging record, one row each (size and how much went in). Optional: a batch without rows has one packaged volume.
- **`batch_logs`** – Timestamped entries captured via the API (brew day notes, fermentation events).

### AI Chat

- **`ai_settings`** – One row: provider, address, key, model, on/off and daily limit. The key is never in an answer of the API.
- **`ai_chats`**, **`ai_messages`** – A user's chats and what was said in them. Deleted with the user.
- **`ai_proposals`** – Recipes the AI suggested: what it would save, the figures shown, the state of the recipe it was made from, and whether it was accepted or dismissed.
- **`ai_photo_consents`** – Who agreed that their Tasting Journal photos go to which provider and address, and when. Deleted with the user.
- **`ai_usage`** – Questions per user per day, for the daily limit. A photo that is read counts as one. See [AI chat](../docs/ai-chat.md).

### Inventory & Ingredients

![Hops](diagrams/database/Hop.png)
![Yeast](diagrams/database/Yeast.png)
![Fermentable Category](diagrams/database/Fermentable_Category.png)

- Each ingredient has its own specialized table (`hops`, `yeasts`, `fermentables`, `miscs`) with characteristics such as alpha acids, attenuation, lovibond, form, and usage hints.
- **`inventory`** rows reference exactly one ingredient type. Quantity tracking lives here so recipes stay immutable.
- Ingredient subtypes (e.g., Adjunct, DryExtract) extend the base fermentable definition rather than duplicating columns.

### Profiles & Process Templates

![Mash Profile](diagrams/database/MashProfile.png)
![Fermentation Profile](diagrams/database/FermentationProfile.png)
![Water Profile](diagrams/database/WaterProfile.png)
![Equipment Profile](diagrams/database/EquipmentProfile.png)

- **Mash profiles** capture temperature steps, durations, and medium (infusion, decoction, etc.). Steps live in `mash_steps` with types defined in `mash_step_types`.
- **Fermentation profiles** manage multi-stage fermentation temperatures/durations, enabling predictive attenuation calculations.
- **Water profiles** describe base mineral content plus recommended adjustments (cations/anions/acid additions).
- **Equipment profiles** define tun volumes, boil-off rates, mash water limits, strike temperatures, and batch size defaults.

### Reference Data

- **`beer_styles` / `style_categories` / `style_guideline_sources`** – Mirror BJCP hierarchy. Use `/refresh-beer-styles` to re-import from canonical sources.
- **`choices` tables** – Enumerate units, usage types, and permissible categorical values (e.g., `HopUsage`, `YeastType`). Each has matching Pydantic enums.

## Entity Relationship Highlights

- Recipes reference `equipment_profile_id`, `mash_profile_id`, `fermentation_profile_id`, and `water_profile_id`, ensuring brew-day calculations always have the necessary context.
- Inventory rows point back to both the base ingredient (`hop_id`, `fermentable_id`, etc.) and the recipe/batch they were last consumed by.
- Device metadata (`devices` table) links to batches for telemetry correlation and to HomeAssistant sensors for discovery.

## Schema Evolution

1. **Model updates** happen inside `services/backend/Database/Models`.
2. **Migration** – run `make db-migrate msg="describe change"` followed by `make db-upgrade` or `alembic upgrade head` inside `services/backend`.
3. **Seed data** – update `services/backend/seeds` as needed and rerun the script you changed (`python -m seeds.<script>`; each is idempotent).
4. **Documentation** – adjust or add `.puml` diagrams under `docs/diagrams/plantuml/ERD` and re-run `scripts/render_plantuml_diagrams.py` so this page stays in sync.

> ⚠️ **Aggregated ERDs** (`ERD.puml`, `Inventory.puml`, `Recipie.puml`, `ingredients/Fermentable.puml`) include nested `@startuml` blocks and cannot be auto-rendered. Keep them for design context, but favor the atomic diagrams above for automation and wiki embeds.
