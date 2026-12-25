# Thin routers + service layer (backend)

> Status: adopted incrementally. Tracking issue: #4.

## The pattern

FastAPI route handlers in `services/backend/api/endpoints/` should stay **thin**:
they handle HTTP concerns only — parse/validate the request, call into a service,
map results/errors to responses. Business logic (calculations, scaling,
matching, scraping, import/export, schema management, …) lives in the **service
layer** under `services/backend/modules/`.

```
HTTP request
   │
   ▼
api/endpoints/<domain>.py   ← thin router: auth, params, response shaping
   │  delegates to
   ▼
modules/<domain>_service.py ← business logic: pure where possible, unit-tested
   │  uses
   ▼
Database/Models, Database/Schemas, other modules
```

### Guidelines

- **Routers do not contain business logic.** They call service functions and
  translate outcomes into HTTP responses (`HTTPException`, status codes).
- **Service functions are pure where possible** — they take plain values /
  Pydantic schemas and return values, performing no I/O. This makes them
  directly unit-testable without a `TestClient` or a database. When a service
  must touch the DB, it takes an explicit `Session` argument.
- **Each service has unit tests** in `tests/test_modules/`.
- Domain constants (unit conversions, enums-as-sets, thresholds) live with the
  service that owns them, not in the router.

## Examples already following this

- `modules/recipe_service.py` — recipes, extracted from
  `api/endpoints/recipes.py`: the pure metric calculation (ABV/IBU/SRM), value
  scaling and scale preview, and (#305) recipe CRUD, the per-type ingredient
  rows, stock links, clone, delete with the #314 batch guard, scale-apply,
  versions and BeerXML import/export. The stateful functions take a `Session`
  and refuse with `RecipeError` subclasses (`RecipeNotFound`,
  `DuplicateRecipeName`, `RecipeHasBatches`, ...) that the router maps in one
  `_HTTP_STATUS` table. Clone and scale-apply stage their writes without
  committing; the router commits inside the same `raise_for_db_write` it
  always used.
- `modules/batch_service.py` and `modules/inventory_service.py` — the batch
  lifecycle (creation from a recipe, status state machine, packaging, delete)
  and batch ingredient stock, extracted from `api/endpoints/batches.py`
  (#305). These take a `Session` and refuse with small domain exceptions
  (`BatchNotFound`, `RecipeNotFound`, `InventoryItemNotFound`, ...) that carry the
  detail text; the router maps each class to its HTTP status in one table.
  `create_batch` stages the recipe copy, the batch, its history row and the
  copied ingredients without committing; the router keeps the one commit and
  the rollback-and-500 around it (#411).
- `modules/stock_ledger_service.py` — the `/inventory` stock ledger: stock
  items, balances, purchases/usage/adjustments, the stock count, the shopping
  list and its order workflow (receive creates the stock item and the
  purchase), the dashboard and the cost reports, extracted from
  `api/endpoints/stock_ledger.py` (#305). Refusals are `StockLedgerError`
  subclasses (`StockItemNotFound`, `CostTooLarge`, ...) mapped in one
  `_HTTP_STATUS` table. The stock count is staged by `stage_stock_count`
  and committed by the router inside the same `raise_for_db_write` it always
  used, so a count is still all or nothing.
- `modules/supplier_product_service.py` — the supplier-product catalog (upsert,
  ingest from URL, image/detail refresh with the LibreTranslate client,
  cross-supplier scoring, library links, price history), extracted from
  `api/endpoints/supplier_products.py` (#305). The functions that fetch a
  product page take the fetcher as `fetch`, so a test can stub the network.
- `modules/beer_style_service.py` — guideline sources, categories and beer
  styles (search, suggest, detailed matching, custom-only edits, fact-check,
  bulk import), extracted from `api/endpoints/beer_styles.py` (#305).
- `modules/calculator_service.py` — the `/calculators/*` answers (which
  inputs are refused as a 422, colour units before Morey, the hop schedule,
  the hop substitution table, hop decay), extracted from
  `api/endpoints/calculators.py` (#305). Pure: no database, no FastAPI. The
  formulas stay in `brewing_calculations`, `colour` and `mash_ph`; the router
  keeps the request and response models, which are the OpenAPI document.
- `modules/ingredient_library_service.py` — the `/library` master catalog:
  library fermentables, hops, yeasts and miscs (filtered lists, the SRM that
  follows an EBC, soft or hard delete), the price history with its
  write-through to the ingredient's current price, and the search across all
  four types, extracted from `api/endpoints/ingredient_library.py` (#305).
  Refusals are `IngredientLibraryError` subclasses mapped in one
  `_HTTP_STATUS` table. The five `/library/suppliers` routes are plain CRUD
  and still hold their own queries.
- `modules/mash_profile_service.py` — mash profiles and their steps: the
  built-in templates and creating a profile from one, the unique-name rule,
  delete, and step CRUD, extracted from `api/endpoints/mash_profiles.py`
  (#305). A taken name is two errors because it has always been two answers:
  `MashProfileNameTaken` is the pre-check (400), `MashProfileNameConflict` is
  the database's `uq_mash_name` closing behind it (409). The owner of a new
  profile is passed in; the router reads it off the token.
- `modules/supplier_service.py` — the scraping suppliers behind
  `/suppliers`: supplier CRUD with the unique-name pre-check, the one scraper
  configuration per supplier, the checks before a manual scrape and the
  scrape itself (`run_scrape`, which the router hands to a background task;
  it opens its own session), the scraper log, and the CSV / JSON product
  imports (decoding, the row cap, the per-format row parsing; the upsert stays
  in `modules/supplier_import.py`), extracted from
  `api/endpoints/suppliers.py` (#313). Refusals are `SupplierError`
  subclasses mapped in one `_HTTP_STATUS` table; `TooManyImportRows` is the
  one the router answers with the shared `too_many_rows` 413 instead. The
  router still reads the upload (that is HTTP) and keeps its rollback-and-500
  answers around the service calls.
- `modules/ingredient_substitute_service.py` — substitute groups and their
  entries (`/substitutes`): CRUD, the group summaries (entry count, sorted
  manufacturers), the search over group names, entry names and
  manufacturers, the manufacturer list and the bulk import that reuses groups
  and skips known manufacturers, extracted from
  `api/endpoints/ingredient_substitutes.py` (#313).
- `modules/yeast_management_service.py` — yeast strains, harvests (the
  generation that follows the parent, the genealogy) and the stored viability
  of an inventory yeast, extracted from `api/endpoints/yeast_management.py`
  (#313). Whether the viability is stored is the caller's to say
  (`store=`); the router passes `may_write(current_user)`, so a viewer still
  writes nothing (#309). A failed write still goes through
  `raise_for_db_write` in the router.
- `modules/fermentation_profile_service.py` — fermentation profiles and their
  steps with the unique-name rule, extracted from
  `api/endpoints/fermentation_profiles.py` (#313). A taken name is
  `FermentationProfileNameTaken` from the pre-check and
  `FermentationProfileConflict` from `uq_fermentation_profiles_name` behind it
  (both 409, same sentence); the service rolls back before raising the second.
  The pre-check is a `name_check=` argument the router fills from its own
  `_assert_name_available`, so a test can switch it off there and reach the
  database's net.
- `modules/tasting_service.py` — the dated tastings of a batch, and the copy of
  the latest in the batch's own `taste_*` columns. Every write of either goes
  through it, also a `PUT /batches/{id}` that sends `taste_*` and a Brewfather
  import.
- `modules/journal_service.py` — the Tasting Journal (`docs/tasting-journal.md`):
  entries, which are `tastings` without a batch, their photos, the limits and
  the export. Every query starts from `_own()`, which is by user. Its refusals
  carry their sentence and the router maps them to 404/409/422.
- `modules/journal_photos.py` — those photos as files: checked, turned upright,
  shrunk, and without metadata; served only through the API.
- `modules/shared_recipes.py` — the public recipe collection
  (`docs/shared-recipes.md`): the one place that contacts it, its cache, the
  list with search and filters, one recipe, the copy to a user's own recipes
  (through `recipe_service.create_recipe`) and the preview of what sharing a
  recipe would publish. The read functions take plain arguments and no
  request, so other backend code can call them. Its errors carry their detail
  and `api/endpoints/shared_recipes.py` maps them to 404/409/502/503.
- `modules/shared_recipe_format.py` — the shared file format, both ways: the
  Pydantic models of a file, a file as this app's recipe and a recipe as a
  file, and the figures worked out by the app's own estimate code. No network
  and no database.
- `modules/make_it_mine/` — a recipe turned into one that can be bought here
  (`docs/make-it-mine.md`): `equivalents.py` knows which product is which
  ingredient and what can replace it, from a file in the app; `offers.py` finds
  what the shops in the catalogue sell of it; `service.py` makes the plan, works
  out a version's figures and saves it with its shopping list. Nothing here
  contacts a shop.
- `modules/ai_chat/` — the optional AI chat (`docs/ai-chat.md`):
  - `transport.py` is the only way to a provider: which addresses are allowed,
    time and size limits, no redirects. `providers.py` speaks their
    protocols (Mistral Chat Completions, Anthropic Messages, OpenAI Responses,
    OpenAI-compatible Chat Completions) and gives `turn.py` one shape for all.
  - `settings.py` is the only code that reads the key. `errors.py` holds every
    message a user can see and redacts keys from what a provider says.
  - `turn.py` writes one answer in the event loop and holds no database session
    while it waits: each look-up and the final save open a short one in a thread.
  - `proposals.py` checks a suggested recipe against the recipe schemas, works
    out its figures and changes, and saves it through `recipe_service` when a
    person accepts it. `chats.py` stores the chats and counts the daily limit.
  - `photo_reading.py` reads a photo of the Tasting Journal: one question without
    tools, whose answer is checked field by field and returned as suggestions. It
    is a `turn.Work`, as an answer of the chat is. `photo_consent.py` knows who
    agreed to which provider.
- `api/ai_tools.py` — what the AI may look up. It sits in `api/` because it
  calls the endpoint handlers and services as the asking user, and builds every
  result key by key, so a new column is not sent by default.
- `modules/product_scraping.py` — HTML parsing (package size, description,
  best image) extracted from `api/endpoints/supplier_products.py`.
- `modules/style_matching.py` — beer-style scoring/confidence extracted from
  `api/endpoints/beer_styles.py`.
- `modules/product_matching.py` — alias-/manufacturer-aware supplier-product
  matching used by `api/endpoints/product_matching.py`.
- `modules/schema_manager.py` — startup schema management used by `main.py`.
- `modules/admin_account.py` — the admin-account startup step (seed, recover,
  or report) used by `main.py` and read back by `api/endpoints/health.py`.
- `modules/seed_catalog.py` — the default source water profile, the one seed
  that stays on the startup path.
- `modules/brewing_calculations.py`, `modules/water_style_targets.py`,
  `modules/beerxml_parser.py`, `modules/beerxml_exporter.py`,
  `modules/brewfather_importer.py`, `modules/pagination.py`,
  `modules/product_variants.py`.

## Migrating an endpoint

1. Identify business logic inside a route handler (loops, calculations,
   multi-step orchestration, data transformation).
2. Move it into `modules/<domain>_service.py` as a function that takes plain
   inputs (and an explicit `Session` only if DB access is required).
3. Replace the inline code in the router with a call to the service.
4. Add unit tests for the service in `tests/test_modules/`.
5. Keep the route handler focused on request/response and error mapping.

This is being done incrementally (#305, then #313). `recipes.py`,
`stock_ledger.py`, `batches.py`, `supplier_products.py`, `beer_styles.py`,
`calculators.py`, `ingredient_library.py`, `mash_profiles.py`,
`suppliers.py`, `ingredient_substitutes.py`, `yeast_management.py` and
`fermentation_profiles.py` now call services.

A move is a refactor: the OpenAPI document (`app.openapi()`) must come out
byte-identical, the existing endpoint tests stay as they are, and the new
service tests call the functions directly.
