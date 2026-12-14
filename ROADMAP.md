# HoppyBrew Roadmap (Post-Migration)

This roadmap outlines how to evolve HoppyBrew from its semester-project baseline into a production-ready, self-hosted brewing management platform. Timelines are indicative (assuming part-time focus across mixed human/AI contributors); adjust once team capacity is firm.

## Current State Snapshot
- FastAPI backend provides broad CRUD coverage but needs refactoring: environment config is brittle, some routes reference non-existent relationships, and several modules remain placeholders.
- Nuxt 3 frontend renders rich UI components yet still consumes mock/local data, lacks centralised API access, and needs state management.
- Data ingestion (BeerXML import, BJCP style scraping) exists as scripts but is not integrated or tested.
- Docker Compose works for local dev (two containers since #377: the app and Postgres), though secrets handling is manual.
- Automated testing, linting, and CI are minimal; documentation still references the original course repository.
- Schema management has been handed back to Alembic (#219). The chain was baselined at `0040_baseline`, generated from `Base.metadata`, with the 42 earlier revisions archived in `migrations/versions_archive/`; `alembic check` now gates every PR. Startup only ever runs `alembic upgrade head`: no `create_all` on PostgreSQL, no column bridge, no fallback - a failed migration stops the container instead of quietly serving an undeclared schema. The one-release adoption that brought live onto the chain ran on 2026-10-21 and has been deleted, along with the startup housekeeping that used to delete and rename the user's profile rows on every boot (#383); the lifespan is three named steps that each stop startup if they fail. With the chain authoritative, the migration backlog it was blocking shipped as nine revisions `0043`-`0051`: the `inventory` columns are one numeric type (#221), the equipment and mash numerics hold fractions (#220), and the FK indexes (#225), `batches.status` CHECK (#227), profile-name uniques (#224), `batches.equipment_id` SET NULL (#223), supplier-product partial uniques (#384), six stricter ON DELETE actions (#385) and the dropped plaintext `user.password` (#386) are all in, each declared on the models so `alembic check` keeps them honest. See `documents/status/2026-10-21-219-t1-baseline.md`, `documents/status/2026-10-21-219-t2-cutover.md`, `documents/status/2026-10-21-219-t3-lifespan.md` and `documents/status/2026-10-21-219-t4-migrations.md`.
- Brewing devices can send readings as of release 5 (Integrations part (a)): `POST /api/ingest/ispindel` accepts the stock iSpindel firmware's JSON over the LAN, authenticated by a random per-device token stored as a SHA-256 digest and shown once in Settings -> External Devices. It is the only route exempt from the JWT middleware, by two independent decisions that are both tested. Readings carry `device_id`, `source` and the raw device body; devices carry a batch assignment, `last_seen_at` and an assignment history. Ten revisions `0052`-`0061` shipped it, applied to a live database with 0 devices and 0 readings. See `documents/status/2026-10-21-device-ingest-ispindel.md`.
- A device's readings can be forwarded on to Brewfather as of release 6 (Integrations part (a2)): a device may carry the `log.brewfather.net/ispindel?id=...` URL the brewer already has, and HoppyBrew relays the firmware's own body (minus our token) after the reading is stored and answered, so pointing an iSpindel at HoppyBrew no longer means giving up its Brewfather history. Off unless a URL is entered, per device, with an allowlist at the API boundary (`log.brewfather.net`, `/ispindel`, an `id`) so the field cannot aim the server at the LAN; the URL is stored as entered but never returned in full, never logged and never retried. Two revisions `0062`-`0063` add four nullable columns to `devices`, against a live database that still has 0 of them. Still unbuilt in this area: the on-demand Brewfather *readings importer*, and the Home Assistant entity bridge for the Inkbirds. See `documents/status/2026-10-21-brewfather-forward.md`.
- The app renders with no internet as of release 15 (#374). Until then every page depended on `api.iconify.design`: `nuxt-icon@0.6`'s Icon.vue awaited `loadIcon()` at the top level of its `<script setup>`, making all ~550 `<Icon>` instances async components inside the layout's Suspense boundary, so an unreachable CDN rendered the whole app as an empty comment node. Icons are now bundled by `@nuxt/icon@^1.15.0` from ten local `@iconify-json/*` collections -- 231 glyphs, 70 KB uncompressed, inlined into the client chunk at build time -- with `provider: 'none'` and `fallbackToApi: false` so a missed glyph can never become a request. `@nuxt/icon` v2 is not an option while this app is on Nuxt 3: it requires Nuxt >= 4. `test/icons/iconNames.spec.ts` fails CI on a name that does not exist, and the route smoke sweep asserts zero icon-CDN requests instead of stubbing them. Release 15 also made "Clone recipe" work for the first time (#375), with the T8 ownership rule applied to a copy path: a clone never copies or moves the brewer's shared equipment/water/style rows; and gave the brew day an alarm (#324) at the mash total, each boil addition's add-point and flame-out -- a generated Web Audio tone plus a notification and an in-page toast, fired once per event through a key persisted in `brew_day_state`. The alarm re-unlocks from any later gesture (the Start buttons are hidden while a timer runs), listening for `pointerdown`/`pointerup`/`touchend`/`click`/`keydown` rather than `pointerdown` alone -- on a touch screen the user activation arrives with `pointerup`/`touchend`, not with the finger going down. See `documents/status/2026-10-22-374-375-nothing-is-missing.md`.
- The brewing calculators speak litres, kilograms, grams and degrees Celsius as of release 16 (#401). Six endpoints and six Tools tabs were still in US units; each field was **renamed** rather than redefined (`weight_oz` -> `weight_g`, `batch_size_gal` -> `batch_size_l`, `mash_temp_f` -> `mash_temp_c`, `volume_gal` -> `volume_l`, `grain_bill_lbs` -> `grain_bill_kg`, `amount_oz` -> `amount_g`, and the strike-water response), so a request in the old shape is a 422 on the missing new field -- the pattern release 7 set for priming. One of the six was not merely in the wrong unit: `calculate_strike_water` applied the **metric** heat-ratio constant 0.41 to a ratio in quarts per pound, 2.09 times too much overshoot, so Palmer's own worked example came back as 178.9 F where the answer is 165 F -- 7.7 C too hot to mash at. It had no caller, which is why it sat there: only Priming and Hop Schedule ever asked the backend, and the other eight Tools tabs computed in the browser from the page's own imperial copies of formulas that `composables/useCalculators.ts` already had in metric. Those copies are deleted and the tabs call the composable, so the frontend has one implementation per formula; the colour tab now leads with EBC (the scale the rest of the app uses) with SRM beside it. Every formula is tested against a named source -- Palmer ch. 5 for Tinseth, Morey 1992 for colour, Palmer's strike-water worked example, White and Zainasheff for the 0.75 M cells/mL/degP ale rate -- and where a formula was already right the metric answer matches the published US form after conversion (IBU to 1.1e-4, colour to 2.8e-16, dilution bit-identical). Release 16 also fixed #401: ten triggers in a four-column `TabsList` pinned to `h-10` drew two rows over the card on a phone; the shared list is `min-h-10 flex-wrap` and the Tools strip is three columns on a phone, measured at 390x844 as four rows of 114x40 with 8 px of air above the card. See `documents/status/2026-10-24-401-tools-metric-units.md`.
- An expired Cloudflare Access sign-in explains itself as of release 17 (#433). The Access session on the public hostname lasts 168 hours, and when it lapsed the app said "NetworkError when attempting to fetch resource." -- the browser's wording for a `fetch` that is not allowed to follow Access's cross-origin 302, printed as though the dashboard were broken. The service worker hid the cause by answering every navigation from the precached shell, so Cloudflare was never asked and the PIN page never appeared. A thrown API request is now diagnosed once, in the `lib/authFetch.ts` wrapper every call already goes through: one probe of `/health` (the only request that ever carries `X-Requested-With`, which is what makes the edge answer a readable 401 rather than an opaque redirect) tells three cases apart -- the Access sign-in expired, the server unreachable, and the app's own 401, which is unchanged. Ten simultaneous failures give one probe and one banner. **Sign in again** is a top-level navigation to the new `GET /api/reauth?next=<path>`, the one path the service worker is configured to leave alone, so Access can intercept it and return the user to the page they were on; `next` is refused rather than repaired, so it is either returned exactly as sent or replaced by `/`. No migration. See `documents/status/2026-10-24-433-access-sign-in-expired.md`.
- Every beer style says what it is and where it is written down as of release 18 (#438). `/beer-styles/330` read "No detailed description available for this style" because `scripts/scrape_ba_styles.py` flattened the Brewers Association page with `get_text()` and kept only OG/FG/ABV/IBU/SRM/EBC -- all 142 BA rows had an empty `description`, and the same filter dropped 26 styles outright for having text but no numbers. No style had a source link either: `BeerStyleBulkImportItem` carried `url` and the mapping did not copy it, so the "Source" link the page has had since #45 never appeared on any of the 390 rows. And what was kept was mislabelled -- colour, clarity, body and the notes went only into `description`, which the page renders only when every other section is empty, while `fermentation_characteristics` showed under "Mouthfeel" and `bitterness_description` under "Comments". Structural BeautifulSoup parsers in `Services/style_scrapers/` now read the blocks (BA: `div.beer-style > ul.list-with-heading[id]`, 168 styles; World Beer Cup: `div.beer-style-descriptors` under its heading, 193), one mapping function puts each field under its own heading with the whole text in `description` for search, and the upsert matches on (source, name) and writes in place -- never a delete-and-reinsert, because a style id is both a foreign key from `recipes` and the page's URL. `replace_existing` is gone from `/beer-styles/bulk-import` for the same reason. A source whose page parses to under 90% of the rows already stored is refused outright, since the refresh writes NULLs and a challenge page would otherwise blank every row. `POST /refresh-beer-styles` finally writes `beer_styles` (it only ever wrote the legacy `style_guidelines`, which nothing reads) and reports inserted/updated/unchanged on the run row; `docker exec hoppybrew-app python -m tools.refresh_beer_styles --dry-run` does the same on a server with no admin password. Against a copy of live: 26 inserted, 372 updated, then 398 unchanged on a second run, with the 62 recipes still pointing at the same 23 style ids. The Brewers Association source is renamed in place to 2026 -- all 142 stored rows match the 2026 page by name with zero differences across all six figures. One revision `0071` adds two nullable count columns. See `documents/status/2026-10-25-438-style-text-and-sources.md`.

- Accounts can be managed, and a brewer can no longer promote itself, as of release 18 (#436). Live had one account -- an admin -- from 2026-07 until 2026-10-25, when a second one with the `brewer` role appeared; `PUT /users/{id}` checked only "my row or admin" while the body carries the whole row, so `{"role": "admin"}` on your own id answered 200. `role`, `is_active` and `username` are now admin-only on **every** account including the caller's own (a rename invalidates that user's token: the JWT subject is the username), a self password change requires `current_password` while an admin's reset of someone else's does not, and nothing may leave the install with no active admin -- demoting, deactivating or deleting the last one is a 409, as is deleting the account you are signed in with. `/auth/token` also stopped handing a deactivated account a working token it only tripped over on its next request. The frontend gained `/users` (admin only; a brewer reads "Admins only" and the page fires no request) and `/account` for everyone, plus `useCurrentUser` -- until this release nothing called `/auth/me`, so the app could not gate anything on a role. No migration: every column already existed. See `documents/status/2026-10-25-436-users-page.md`.
- Recipes and batches belong to somebody as of release 19 (#444). Nothing in the schema referenced `user.id`: the install had accounts and it had brewing data, and no column connected the two. `0072` adds a nullable, indexed `owner_id` to `recipes` and `batches` and **changes no data** -- assigning the 70 recipes and 34 batches that already exist is a separate admin action (`POST /users/{id}/adopt-unowned`, idempotent), because the app is being prepared for open source (#360) and no username may be baked into the chain. The FK is `ON DELETE RESTRICT`: `CASCADE` would delete a brewer's records with their login and `SET NULL` would silently un-own them, so `DELETE /users/{id}` now answers 409 naming the counts and pointing at reassignment or Deactivate, which #436's own docstring asked T15 for. Five create paths stamp the signed-in user, and two needed care: `clone_recipe` copies every mapped column it is not told to skip, so without `owner_id` in that skip set B's clone of A's recipe belonged to A; and `POST /batches` writes **two** rows -- the batch and the `is_batch` recipe snapshot, which is why live's 70 recipes are 36 recipes and 34 snapshots -- so both take the creator's id and reassigning a batch moves its snapshot with it. Auth-off installs leave `owner_id` NULL with no branch anywhere, because `require_writer` already returns None then. The owner is served **by name**, not as an id, because #436 made `GET /users/` admin-only and a brewer cannot resolve one; an unowned row reads "Unassigned", never blank and never 0. Visibility is unchanged: everyone still sees and edits everything. `recipes.brewer` is untouched -- on an imported library it often names the shop or kit, which credits whoever wrote the recipe, a different question from which account it belongs to. See `documents/status/2026-10-25-444-recipe-batch-owner.md`.
- Equipment, mash, water and fermentation profiles belong to somebody too (#447, owner's decision of 11 Dec 2026). `0086_profile_owners` gives the four tables #444's column -- nullable, indexed, `ON DELETE RESTRICT`, no default -- and **changes no data**; existing profiles are adopted by a separate admin call, `POST /users/{id}/adopt-unowned-profiles` (idempotent; `adopt-unowned` still means recipes and batches only, because the users page says so). Create paths stamp the signed-in user (a duplicated water profile belongs to whoever duplicated it, and a Brewfather import owns the profiles it creates but not the ones it reuses); `PATCH /<profile>/{id}/owner` reassigns, admin only; `DELETE /users/{id}` names profile counts in its 409. Recorded, not enforced: everyone still sees and edits every profile. **Inventory and the stock ledgers deliberately have no owner** -- a hop in a jar belongs to the install. Not yet in the UI: an owner badge on the profile pages and a button for the profile adoption.
- One word, one meaning for "who made this" (#446). `owner_id` (recipes, batches, the four profiles) is the only column that names an account. `0088_drop_inv_txn_created_by` drops `inventory_transactions.created_by`, the second `created_by` nothing ever wrote (`0081` dropped `beer_styles.created_by`). `stock_transactions.created_by` stays and keeps its name: free text that holds a process name or, for a stock count, a username -- a label, never joined to `user.id`; stock has no owner (#447). `modules/recipe_ownership.py` (which library rows go with a deleted recipe) is not renamed either; both are documented where they are defined and pinned by `tests/test_endpoints/test_owner_like_fields.py`.
- Five columns hold what the app puts in them (#604, #558, #602, #607). `0089_column_types`: a batch's misc (`inventory_miscs.amount`, `.time`, `.batch_size`) and a malt's colour (`recipe_fermentables.color`, `inventory_fermentables.color`) were INTEGER and are DOUBLE PRECISION -- PostgreSQL stored the batch's copy of a 2.5 g misc as 2 and a 1.6 SRM malt as 2; `stock_transactions.unit_cost` goes from NUMERIC(10, 4) to (14, 8), so a 25 kg sack at 38.90 is 0.001556 a gram and not 0.0016; a batch's fermentable gets the recipe row's `add_after_boil`, and a shopping-list row the unit it was received in (`received_unit`). No cast changes a value. Four data steps, each logged and each a no-op on a second run: a rounded misc takes its decimals back from the batch's snapshot where the name is there once; `add_after_boil` is filled from the snapshot (else the recipe it came from) where the rows of that name agree; a unit cost is recomputed as `total_cost / quantity` only where it is that figure rounded to four places and no longer gives the total (`total_cost` is never written); `received_unit` comes from the row's purchase. Malt colours cut before this are not recovered: an imported malt stays whole until it is imported again. Pinned by `tests/test_migrations/test_column_types_postgres.py` and `tests/test_modules/test_column_types.py`.
- Rounding leftovers (#622, #618). `0090_rounding_leftovers`: `supplier_products.price_per_unit` goes from NUMERIC(10, 4) to (14, 8) and is recomputed as `price / package_size_value` where it is that figure rounded to four places; `recipe_hops.time` and `inventory_hops.time` become DOUBLE PRECISION and a rounded time takes its decimals from the row's own `display_time` ("7.5 min"); a Brewfather style's IBU, cut by `int()`, takes its decimals from the recipes' `styles` copy where they agree; a library fermentable created with EBC 0 gets SRM 0. Each step logs its count. The Brewfather import keeps IBU and hop-time decimals, recipe scaling no longer rounds a misc's `batch_size`, and the four ledger write schemas hold every string to its column. Malt colours of imported batches are not recoverable: `batches.brewfather_data` has never held the ingredients. Pinned by `tests/test_migrations/test_rounding_leftovers_postgres.py` and `tests/test_modules/test_rounding_leftovers.py`.
- What the hobby costs (#688). `0091_order_vat_currency` adds `vat_rate` (NULL is the old flat 20 %), `order_cost_gross` (EUR with VAT as invoiced; NULL is `order_cost * (1 + rate)`), `currency` (default EUR) and `original_cost_gross` to `wanted_items`; `order_cost` stays EUR without VAT, and no existing row changes. `POST /inventory/orders/import` (admin only) records one past order from its invoice as received rows with no stock transaction, idempotent on supplier + reference, refusing lines that do not add up to the total; a '/' in a reference is stored as '-' (#699). `GET /inventory/spending` totals every ordered, shipped or received row per year, supplier, country and category group, and `/inventory/spending` shows it. Pinned by `tests/test_endpoints/test_order_import_688.py` and `tests/test_migrations/test_order_vat_currency_postgres.py`.
- Every stored colour says who wrote it (#558). `0092_colour_source` adds `color_source` to `recipe_fermentables` and `inventory_fermentables` and `est_color_source` to `recipes` (VARCHAR(20), NULL on every existing row; no other column changes). The importers, the API, clones, batch copies and the brew-day recompute fill them (`brewfather`, `beerxml`, `entered`, `computed`), and an edit that leaves a colour as it was keeps its marker, so NULL keeps meaning "written before 0092". `python -m tools.repair_colour_scale` (a dry run unless `--apply`) now also converts pre-#557 BeerXML malts (Lovibond in the SRM column), their batch copies and new-recipe-form colours (EBC in `est_color`) where the row's own `display_color`, its form-shaped estimates or its `created_at` against #557's merge show it, lists the rest with the reason, and takes `--lovibond ROW=N` / `--ebc RECIPE=N` for rows a person has decided. Pinned by `tests/test_migrations/test_colour_source_postgres.py`, `tests/test_endpoints/test_colour_source.py` and `tests/test_modules/test_repair_colour_scale_recipes.py`.

- A recipe can be scaled to another batch size (#452). A brewer may brew 50 L because shop kits come scaled to 25 and buying two is simplest, but the hardware allows anything -- so a recipe written for 15 L needed one press to become a 50 L one. Half the feature was already in the repo and nothing said so: `POST /recipes/{id}/scale` has always computed a scaled recipe and returned it with **no `db.commit()` anywhere**, and no frontend code has ever called it, so a button wired to it would have shown new weights and the next page load the old ones. `POST /recipes/{id}/scale/apply` is the half that was missing. The maths is deliberately uniform, and that is what makes it testable: gravity points are `(weight x yield x efficiency) / volume` (Palmer ch. 12), Tinseth IBU is `utilisation x alpha mg/litre` and Morey colour takes MCU = `weight x colour / volume`, so a factor applied to both weights and volumes cancels in all three -- the acceptance test is that OG, FG, ABV, IBU and colour come back **identical**, which fails if any one amount is scaled by the wrong factor, missed, or scaled twice. Water ion concentrations are ppm and do not scale; only `water.amount` does. The stored estimates are left alone rather than recomputed, because recomputing them moved live recipe 18's Brewfather-imported 89.2 IBU to this app's own 96.9 (#454) the moment Scale was pressed -- a change the brewer would reasonably blame on scaling. The pre-scale recipe goes into `recipe_versions` first, a table that had 0 rows on live because nothing used it, so there is an undo; an `is_batch` recipe is refused with 409 since rewriting it would change what the app says you brewed, though the preview stays open on those. Two bugs the preview found that the unit tests could not: the four ingredient collections had no `order_by`, so an UPDATE moving a row to the end of the heap reordered recipe 18's 15 hop rows (a hop schedule silently reordering itself after any edit, and before/after tables pairing the wrong rows) -- now fixed on the relationships, for every read path; and `display_amount` wins over the number it describes in `formatAmount`, so scaling clears it rather than leaving a string that shows the pre-scale weight. No migration. Still open from the same report: #451, the equipment-profile half -- a profile should describe the pot, not the batch, and live has 40 `equipment` rows for 5 actual pots, every one of them a per-recipe import snapshot. See `documents/status/2026-10-25-452-recipe-scaling.md`.

- An equipment profile describes the pot (#451). The owner: *"this should only be 1 type since this is mearly a single pot [...] the batch size has nothing to do with the hardware. a 70 liter pot can take up to 70 liters."* Live's `equipment` table held **40 rows and not one shared profile** -- every row had a `recipe_id`, so all 40 were per-recipe snapshots of **5 actual pots**, and the library the Equipment Profiles page lists was empty. Two structural causes, both ended here. The importer matched on the name *and all twelve values*, including `batch_size`, `boil_size`, `boil_time` and both efficiencies, which differ on every recipe -- so the match never succeeded and it wrote `Kettle 70L (7)` instead, every time; it matches on the base name plus the hardware fields now, as mash and fermentation profiles have since #137. And `equipment.recipe_id` with `cascade="all, delete-orphan"` made a library row *belong* to one recipe, which is what forced a copy per recipe and what put a library table into `recipe_ownership`'s detach list (#411 note 7); the link runs the right way round as `recipes.equipment_id`, ON DELETE SET NULL, so the library survives a recipe delete because the schema says so. The three plan columns are **dropped**, measured first: `batch_size` equalled the owning recipe's in **40/40** rows and `boil_time` in **40/40**, while `boil_size` was the recipe's value truncated to a whole number (#220's residue). `max_volume` replaces them -- the number that defines a pot and that this table never had -- read from the profile's name, not from Brewfather's `boilSize`, because the first draft did that and rebuilt the bug in one line. Three revisions `0077`-`0079` add the columns, merge the rows and drop the old ones; the merge **asserts the eight hardware columns agree inside each group before deleting anything** and raises if they do not, repoints batches *before* deleting duplicates (`batches.equipment_id` is SET NULL, so the other order blanks them silently), gives each survivor its group's mean efficiency rather than an arbitrary row's, and fixes three wrong import mappings on the way (#453): `tun_volume` held `mashTunDeadSpace`, `top_up_kettle` held `postBoilKettleVol` -- the batch size on 23 rows -- and `hop_utilization` was Brewfather's factor of 1.0 read as 1 %. Applied to a restored live dump: 40 rows become 5, **40 recipes and all 34 batches keep their own pot**. The downgrade cannot restore the 35 deleted rows, so the rollback for this release is the pre-deploy dump plus the previous image. One bug found on the way: `EquipmentProfileBase.calc_boil_volume` was `bool = False` over a nullable column and FastAPI validates responses against the same class, so a single stored NULL was a 500 on `GET /equipment`. `POST /recipes/{id}/scale-to-equipment/{eid}` is removed -- it scaled a recipe to the *equipment's* batch size, the premise the report rejects, and nothing called it. See `documents/status/2026-10-25-451-equipment-is-the-pot.md`.

## Guiding Principles
- Stabilise foundations before adding features; prefer incremental refactors backed by tests.
- Treat the API schema as the contract between backend and frontend—document and enforce it.
- Optimise for self-hosted deploys: deterministic setup, observable services, graceful degradation without external SaaS.
- Use the AI agent network to parallelise work but keep a single source of truth (this roadmap, TODO list, status logs).

## Phase 0 – Baseline & Environment (Week 1)
**Goals**
- Fix critical bugs preventing reliable local/dev deployments.
- Establish observability into the current code so subsequent work is measurable.

**Key actions**
- Repair PostgreSQL connection string handling, confirm migrations/migrations strategy, and eliminate blocking database polling loops.
- ✅ Remove template/config placeholders in README and setup docs; publish `.env.example` - COMPLETED
- Audit and prune dead code (placeholder modules, scripts that run on import).
- Capture a “current architecture” snapshot (system diagram, API inventory) for the coordinator.

## Phase 1 – Backend Stabilisation (Weeks 2–4)
**Goals**
- Harden domain models, services, and data integrity.
- Provide reliable APIs for core entities (recipes, batches, inventory, references, style guides, users).

**Key actions**
- Align ORM relationships with schemas; add missing relationships or adjust queries (e.g. batch inventory loaders).
- Introduce application services/helpers to reduce endpoint duplication and centralise validation.
- Implement proper user/account flows (auth skeleton, RBAC hooks) or explicitly defer them with clean stubs.
- Establish Alembic migrations and seed data covering demo users, sample recipes, BJCP styles.
- Expand backend test coverage (unit + API) and prepare contract tests for frontend use.

## Phase 2 – Frontend Integration & UX (Weeks 3–6)
**Goals**
- Connect UI to live APIs with robust error/loading handling.
- Improve usability for large datasets (recipes, inventory) and support batch operations.

**Key actions**
- Create a typed API client wrapping Nuxt runtime config; migrate pages away from ad-hoc `fetch` calls.
- Adopt Pinia (or equivalent) for shared state and caching; add optimistic updates and pagination components.
- Replace placeholder dashboards with meaningful metrics sourced from backend endpoints.
- Iterate on critical flows: recipe creation/editing, batch management, inventory tracking, reference browsing.
- ✅ Consolidate inventory ledger naming/routing: `/api/inventory/*`, inventory pages + item detail navigation (remove `Stock` UI terminology).
- ✅ Fix product catalog filters + search: supplier filter works; search includes aliases + description; alias editing on product detail pages.
- Add planning UX: persist per-batch mash/water/fermentation profile selections and provide calendar export (.ics / Google).
- Add component/unit tests (Vitest) and visual regression (if feasible).

## Phase 3 – Data Automation & Integrations (Weeks 5–8)
**Goals**
- Support import/export workflows and automated data refreshes.
- Ensure data provenance and licensing compliance.

**Key actions**
- Finalise BeerXML import/export pipeline with validation, deduplication, and user feedback.
- Refactor beer style ingestion into an idempotent job (requests/BeautifulSoup preferred, Selenium optional) with retry/backoff.
- Persist scrape metadata (source URL, timestamp, checksum) for auditability.
- Explore optional integrations (e.g. Tilt hydrometers, fermentation controllers) and design API hooks for future hardware support.

## Phase 4 – DevOps, Security & Observability (Weeks 6–9)
**Goals**
- Make deployments reproducible and monitorable.
- Protect user data and ensure recoverability.

**Key actions**
- Harmonise Docker images/Compose (production-ready commands, health checks, volumes, backups).
  - 2026-10-20: done for the shape of the deployment - HoppyBrew is now **one app
    image** (FastAPI serves `/api` and the built SPA) plus Postgres, instead of a
    Node container, an API container and a database. One origin, one port, no
    reverse-proxy special case for `/api` (#377).
    The two old images are still published until the live deployment has moved.
- Introduce logging/metrics stack (OpenTelemetry exporter, structured logs, basic dashboards).
- Configure CI/CD (GitHub Actions) with gated merges (lint, tests, type checks, container build).
- Document backup/restore, update, and roll-back procedures for self-hosted operators.
- Conduct a lightweight security review (dependency scanning, auth model, rate limits).

## Phase 5 – Productisation & Stretch Targets (Week 8+)
**Goals**
- Deliver polished features for long-term operation and community adoption.

**Key actions**
- Implement advanced analytics (brew session insights, inventory forecasting).
- Add collaboration features (multi-user support, activity feeds, permissions).
- Package the application for alternative deployments (Helm chart, Unraid template, Docker Hub images).
- Launch public documentation site (e.g. Docusaurus/GitBook) fed from project docs.

## Cross-Cutting Streams
- **Documentation & Knowledge Sharing**: Keep `SUMMARY.md`, roadmap, and TODO current; maintain ADRs for significant decisions.
- **Quality & Compliance**: Enforce formatting/linting, run security scans, review licensing for imported data/branding.
- **Community & Feedback**: Collect structured feedback (issues, discussions), publish release notes, and plan increments accordingly.

## AI Agent Collaboration Plan
Leverage multiple specialised AI agents orchestrated by a coordinator to manage scope without overwhelming context windows.

| Role | Core Responsibilities | Preferred Inputs | Expected Outputs |
| --- | --- | --- | --- |
| **AI Coordinator (Architect/PM)** | Maintain roadmap/TODO, prioritise work, summarise progress, assign tasks to sub-agents, ensure consistency. | Latest roadmap/TODO, status log, open issues, PR summaries. | Updated plan, delegation briefs, integration notes, weekly summaries. |
| **Backend/API Agent** | Implement FastAPI services, ORM models, migrations, backend tests. | Specific endpoint specs, DB schema, failing tests, backend portion of TODO. | PR-ready diffs, migration scripts, API docs changelog. |
| **Frontend/UX Agent** | Build Nuxt components, integrate API client, enforce design system. | Component specs, API contracts, UX feedback. | Component implementations, stories/tests, UI integration notes. |
| **Data/Automation Agent** | Manage BeerXML handling, scraping, data quality checks. | Data source definitions, import/export requirements, sample files. | ETL scripts/services, validation reports, ingestion schedules. |
| **DevOps/SRE Agent** | Docker images, CI/CD, monitoring, secrets management. | Deployment requirements, infra constraints, build logs. | Updated Docker/compose files, CI workflows, runbooks. |
| **QA & Tooling Agent** | Expand automated tests, set up linting/static analysis, measure coverage. | Test plans, failure cases, coverage reports. | Test suites, CI hooks, quality dashboards. |
| **Documentation Agent** | Keep README, guides, and change logs current; produce user/admin docs. | Feature changes, screenshots, release notes. | Markdown updates, diagrams, knowledge base sync. |

**Collaboration Protocol**
1. Coordinator reviews roadmap/TODO, selects priority items, and drafts briefs referencing relevant files and acceptance criteria.
2. Coordinator hands briefs to specialised agents; each agent limits context to their domain plus the brief.
3. Agents deliver diffs or documentation plus a short summary; coordinator performs integration review, resolves conflicts, and updates roadmap/TODO/status logs.
4. Coordinator publishes a daily/weekly summary for human stakeholders and archives context excerpts for future sessions.

**Tooling Suggestions**
- Use a shared glossary/ADR folder (existing architecture docs can seed this).
- Automate notifications (GitHub issues/PRs tagged by agent role) so progress remains transparent.

By following this roadmap and collaboration model, HoppyBrew can transition from a course project into a sustainable, extensible platform for the homebrewing community.

---

## Milestone-Based Planning

The HoppyBrew project follows a milestone-based approach for planning and tracking work; milestones live on GitHub.

### Active Milestones

#### v1.0 - Core Platform Release (Q1 2026)
**Status**: In Progress  
Production-ready self-hosted brewing management platform with core features:
- Stable backend API with authentication
- Recipe management
- Batch tracking
- Inventory management
- Docker deployment
- Essential documentation

#### v1.1 - UX Enhancement (Q2 2026)
**Status**: Planning  
Focus on user experience improvements:
- Enhanced recipe editor
- Improved batch monitoring
- Better inventory tracking UI
- Mobile responsiveness
- Accessibility standards (WCAG 2.1 AA)

#### v1.2 - Integration Features (Q3 2026)
**Status**: Planned  
External integrations and automation:
- BeerXML import/export improvements
- HomeAssistant integration enhancements
- Hardware integrations (Tilt, etc.)
- API webhooks
- Backup/restore functionality

#### v2.0 - Advanced Features (Q4 2026)
**Status**: Future  
Advanced brewing management:
- Multi-user collaboration
- Recipe sharing marketplace
- Advanced analytics
- Equipment profile management
- Cost tracking
- Water chemistry calculator

### Continuous Milestones

- **Technical Debt**: Ongoing code quality and maintenance
- **Documentation**: Comprehensive guides and references

### Issue Triage and Organization

The project uses a systematic approach to issue management:

- **Priority Levels**: P0-critical, P1-high, P2-medium, P3-low
- **Label Taxonomy**: Type, Priority, Area, Status, Difficulty
- **Triage Process**: Weekly reviews and monthly backlog grooming

See the following guides for details:
- [Label Taxonomy](.github/LABELS.md)
- [Contributing Guide](CONTRIBUTING.md)

### Project Health Metrics

**Current Status** (as of 2025-11-11):
- Active Issues: ~30-35 (post-cleanup)
- Issue Labeling: Target 100%
- Priority Assignment: Target >90%
- Milestone Coverage: Target >80%

**Quality Targets**:
- Test Coverage: >70%
- Code Quality: Score >B
- Security: Zero critical/high vulnerabilities
- Documentation: >80% coverage

### Getting Involved

Contributors can find suitable issues using:
- `good first issue` - Easy for newcomers
- `intermediate` - Moderate complexity
- `advanced` - Complex implementation
- `help wanted` - Actively seeking contributors

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed contribution guidelines.
