# Beverage types

HoppyBrew started as a beer app. A recipe and a batch now each say what they
make in `beverage_type`: `beer` or `cider`. This page describes the design,
what is built, and how to add another drink. What cider support means for a
brewer is in the [README](../README.md#cider).

## One batch, type-specific steps

There is one batch model for every drink. The phases (planning, brewing,
fermenting, conditioning, complete), the fermentation tracking, packaging and
the conditioning page do not depend on what is in the fermenter, so they are
shared. What differs is the process around them: beer is mashed and boiled,
cider is made from juice and may be stabilised and back-sweetened.

That difference is data, not a second set of screens. Each type has a
definition:

| Part | Where |
|---|---|
| The allowed values, the default | `BEVERAGE_TYPES` in `services/backend/Database/enums.py` (read by the CHECK constraints, the migration and the API schema) |
| Label, whether it is made from wort, and process steps (key, label, phase, optional, wait) | `services/backend/modules/beverage_types.py` |
| Label, icon, noun, phase names, steps, which planning cards and figures show, ingredient options, brew-day wording, cleaning list, schedule defaults | `services/nuxt3-shadcn/lib/beverageTypes.ts` |
| The list both sides are tested against | `services/backend/tests/fixtures/beverage_types_contract.json` |

The frontend holds what only a screen needs; the backend holds the values and
the step keys. Two tests read the same JSON file
(`tests/test_beverage_types_contract.py` and
`test/lib/beverageTypesContract.spec.ts`), so a type or step added on one side
only fails a test.

The alternative, a separate batch model per drink, was rejected: lists, the
dashboard, the calendar, devices, stock use and Home Assistant all read the one
`batches` table and would each have to read two.

## Rules

- **Existing data is beer.** The column is NOT NULL with default `beer`.
  BeerXML and Brewfather imports, the starter library and every other existing
  create path give `beer`.
- **A batch takes its type from its recipe** when it is created. The batch
  endpoints do not accept the field (422), so it cannot be set or changed.
- **A recipe's type is fixed when it is created**, whether or not it has been
  brewed. `POST /recipes` accepts `beverage_type` (default `beer`). `PUT
  /recipes/{id}` accepts the same value or none and answers 409 for a different
  one; `PATCH` does not accept the field. To change the type, create a new
  recipe. A recipe's ingredients and figures only make sense for one type, so
  this is the simplest rule that cannot leave a recipe half converted.
- `beverage_type` is not the recipe's `type` (BeerXML's brewing method: All
  Grain, Extract, ...).
- `GET /recipes` and `GET /batches` take an optional `?beverage_type=`.

## Cider on the five phases

Statuses are the same for every type; only names and cards differ.

| Phase | Beer | Cider |
|---|---|---|
| Planning | as before | juice and sugar, additives, yeast, fermentation profile; no water, hops, mash or boil |
| `brewing` | "Brewing": initialization, mashing, boil, chilling, cleaning | "Must": prepare must, treat must (optional, 24 h wait), pitch yeast, cleaning |
| Fermentation | as before | same page, with an "After fermentation" card above "Keg or bottle it": stabilise (optional, 24 h wait) and back-sweeten (optional) |
| Conditioning, Complete | as before | same pages; the "After fermentation" card is in the Conditioning page's Setup view too |

The steps of a type are a list (`steps` in the definitions), each with a key,
a label, the phase it belongs to, whether it may be left out and a wait:

| Type | Phase | Steps |
|---|---|---|
| Beer | `brewing` | `init`, `mashing`, `boil`, `chilling`, `cleaning` |
| Cider | `brewing` | `prepare_must`, `treat_must` (optional, 24 h), `pitch`, `cleaning` |
| Cider | `fermenting` | `stabilise` (optional, 24 h), `back_sweeten` (optional) |

A beer's steps are drawn by the brew day as before and are not recorded as
step rows; a cider's are (see the Steps API below).

## Cider batches

A batch is started from a cider recipe like any other ("Brew this" on the
recipe, or the new-batch form, whose recipe list can be narrowed by type) and
takes the recipe's type.

**Planning** shows the cards the definition lists (`planningCards`): style
(ABV and OG only), juice and sugars, additives, yeast and the fermentation
profile. Juice is measured in litres and is not tracked in stock or on the
shopping list; sugar and sweeteners are weighed and are. The option lists of
the additives form come from the definition (`ingredients.batchMisc`), where
the beer lists that used to live in `MiscCard.vue` now are, unchanged
(`test/components/planningMiscOptions.spec.ts`). "Seed Defaults" on the Brew
Schedule leaves out "Water Collection" and names the day "Must Day"; it is
still the `brew_day` milestone.

**Must** (`components/batch/must/`) draws the definition's steps of the
`brewing` phase in the brew day's card:

| Step | What it records |
|---|---|
| Prepare must | The juice and sugar rows are listed, with the preservative warning for a juice that has one. Volume into the fermenter and OG go into the batch's own columns (`fermenter_volume_l`, `measured_og`), with the brew day's prompt. |
| Treat must (optional) | Campden and pectic enzyme can be added to the batch as additive rows (`use` "Must"). Recording the step starts a wait, 24 hours unless changed; the page counts it down. |
| Pitch yeast | Warns while the wait is still running, and can still be recorded. Its time becomes the batch's `fermentation_started_at` when fermentation starts. |
| Cleaning | A cider list, ticked in `brew_day_state` like the brew day's. |

### Steps API

A step done is a row of `batch_steps` (migration `0100_cider_batches`): batch,
step key, done at, wait hours, and optional volume before, gravity before,
gravity after and notes. The API keeps one record per batch and step key.

- `GET /batches/{id}/steps` lists them, oldest first.
- `POST /batches/{id}/steps` records a step (201) or changes the record its
  key already has (200). The key must be one of the batch's type's steps.
  `wait_hours` left out on a first record takes the step's default; 0 means no
  wait. The answer carries `wait_until`.
- `DELETE /batches/{id}/steps/{step_id}` takes a record back.

A wait puts a task on the Brew Schedule for the day it ends (`task_id` on the
record), which is how the calendar and the dashboard's "due today" show it;
taking the record back removes the task, unless it was already ticked off.
Each recorded step except the pitch also writes a system note on the batch's
timeline.

What was added at a step is the batch's own ingredient rows.
`inventory_fermentables.stage` (nullable, same migration) says at which step a
row goes in: what a cider is back-sweetened with has the stage `Back-sweeten`.

**Fermentation, packaging and Conditioning** are the pages a beer uses, and
the code behind them is the same: readings by hand or from a hydrometer,
pressure readings, a fermentation profile (pressurised or not), the chart, the
packaging record and the carbonation estimate do not look at the type. For a
cider `as_brewed` holds only OG, FG, ABV and attenuation, the efficiency
figures of `brew_losses` are null, the "where the wort went" card is not
shown, and the carbonation guide does not read the style name as a beer
family. The batch header shows the type badge.

### After fermentation

The "After fermentation" card (`components/batch/finishing/`) draws the
definition's steps of the `fermenting` phase. It is on the Fermentation page
and in the Conditioning page's Setup view, because both steps are done in the
fermenter by some and in the keg by others. A beer has no such steps and no
card.

| Step | What it records |
|---|---|
| Stabilise (optional) | Potassium sorbate and Campden can be added to the batch as additive rows (`use` "Stabilise"). Recording the step starts a wait, 24 hours unless changed, with the countdown and the Brew Schedule task of Treat must. The card says that sorbate does the work and Campden alone is not enough, and has a hint while the batch holds no sorbate. |
| Back-sweeten (optional) | What went in is added as fermentable rows of the batch with the stage `Back-sweeten`: juice in litres with its gravity, sugar or a non-fermentable sweetener by weight. The record holds the gravity before and after and the volume before. A helper says how much juice reaches a target gravity or ABV: it asks `POST /calculators/back-sweeten` (`modules/must.back_sweeten_plan`), like every calculator, so no formula lives in the browser. |

A back-sweetening row is not part of the must: the planning card, the Must
page, scaling and the as-brewed snapshot leave it out
(`modules/must.starting_rows`, `batchMustRows` in `lib/must.ts`).

**The two ABVs.** The alcohol is made before the sweetener goes in, so it is
counted from the measured OG to the gravity before sweetening (fermented ABV),
and juice thins it: `final = fermented x V / (V + V added)`, where `V` is the
record's volume before (without one: the packaged volume, else the volume into
the fermenter, else the batch size) and `V added` the litres of the
back-sweetening rows. A
weighed sweetener's own volume is ignored. Both are worked out on every read
(`modules/must.finishing_for_batch`) and come with the batch as `finishing`,
which is null for a beer. The packaging save stores the final ABV as
`measured_abv` when the ABV box is left empty. `as_brewed` then has a
"Fermented ABV" and a "Final ABV" row, and the results say whether the cider
was stabilised.

### Warnings

All of these are worked out by the server (`modules/must.py`) and are notes,
never a refusal.

**Can it ferment again.** A fermentable sweetener in a cider can ferment
again: a keg carbonates further and the cider dries out, and bottles must
stay cold or they can burst. The risk stays (`finishing.refermentation_risk`)
unless a stabilise step is recorded, the batch does not show that sorbate was
left out, **and** the sweetener went in after the stabiliser's wait. Sulphite
(Campden) alone does not stop the yeast; the sorbate does, but not a yeast that
is already working.

| The batch | `finishing.sorbate` | With a fermentable sweetener in |
|---|---|---|
| No stabilise step recorded | any | warning: "went in without stabilising" |
| Step recorded; additives with the use "Stabilise" listed, one of them a sorbate | `true` | no warning |
| Step recorded; such additives listed, none a sorbate | `false` | warning: "stabilised without sorbate: Campden alone does not stop the yeast" |
| Step recorded; no such additives listed | `null` | no warning: the record is trusted. The Stabilise card keeps its "no sorbate on this batch" hint |

**The order of the steps.** With both steps recorded, their times are
compared (`must.sweetened_early`). A cider sweetened before it was stabilised,
or before the wait was over, gets a warning in the two cases above that have
none: "went in before the stabiliser had done its work". A step is dated when
its button is pressed, so somebody who records both afterwards gets it too;
undo both, and record Stabilise without a wait first. While the wait runs, the Back-sweeten card says so and still lets the step be recorded.

The additive rows are a plan until the step is recorded, so sorbate on the
list without the step does not count. A sweetener the yeast leaves alone
(`not_fermentable`) is never a risk.

`finishing.warning` carries the sentence, and it is shown in four places: on
the Back-sweeten card, in the packaging sheet, in the packaging save's
`warnings`, and under the Conditioning header, there with a note that the
carbonation estimate is unreliable meanwhile. The results and the packaging
sheet say "without sorbate" where the batch shows it.

**What a sorbate is** is one rule, by the name of the additive
(`SORBATE_PATTERN`: "Potassium sorbate (E202)", "Kaliumsorbat", "E 202"; not
"Polysorbate"). The server decides with it; the Stabilise card uses the same
pattern only to stop offering sorbate to a batch that has it. Both are held
to `services/backend/tests/fixtures/sorbate_contract.json`
(`tests/test_modules/test_sorbate_contract.py`,
`test/lib/sorbateContract.spec.ts`).

**Priming.** `finishing.priming_warning` says what priming this cider with
sugar would do, or is null. The packaging sheet shows it beside the
carbonation choice while "priming" is chosen, and the save repeats it in its
`warnings`.

- Stabilised (step recorded, sorbate not shown to be missing): the yeast
  cannot multiply, so priming sugar will not carbonate it. Force-carbonate it
  in a keg, or leave it still.
- Can ferment again (the risk above): the yeast ferments the sweetener along
  with the priming sugar, the cider carbonates well past the target and
  bottles can burst.
- A dry cider, one sweetened with something the yeast leaves alone, and one
  given sulphite only get no such note.

**Preservatives.** A juice flagged `has_preservatives` is warned about in the
recipe editor, at the top of the recipe and on the Prepare must step.

**Readings after a back-sweetening.** The sweetener raises the gravity. A
reading taken at or after the step's time counts the alcohol there was plus
whatever the gravity has fallen since from the gravity after
(`BackSweetening.abv`), in the fermentation chart's figures and on the
dashboard; the dashboard's gravity-jump alert ignores the jump across the
step. The step's timeline note marks it on the trend.

### Statistics

The dashboard's key figures (litres, OG, FG, volume, attenuation) are also
counted per type (`figures.by_type`) and shown as a split once batches of
more than one type have been brewed. Brewhouse efficiency is a beer's only.
Its board of batches in progress marks each batch with the icon of what it
makes once it holds more than one type (`pipeline[].batches[].beverage_type`).
A back-sweetened cider's attenuation is counted to the gravity before. The
recipe list's average ABV follows the type filter, and the Home Assistant
batch sensors carry a `beverage_type` attribute.

## Cider recipes

A cider recipe has a **must** where a beer recipe has a grain bill. The rows
are still the recipe's fermentables:

| Row | Amount | Strength | Flags |
|---|---|---|---|
| Juice (`type` "Juice") | litres (`amount_is_weight` false) | `potential` is the juice's own SG; the editor also takes Brix and converts it | `pasteurised`, `has_preservatives` |
| Sugar, honey, concentrate, sweetener (`type` "Sugar") | kilograms | `yield_` is the share that is sugar: 100 for sugar, the Brix for a syrup (blank in the editor means 100) | `not_fermentable` for a sweetener yeast leaves alone (lactose, erythritol, xylitol, stevia) |

A concentrate is weighed, not poured: its gravity is far outside what a
gravity field accepts, and its Brix is on the label.

Additives are the recipe's miscs, with the types and uses a cider has
(nutrient, enzyme, stabiliser, acid, tannin; must, primary, secondary,
stabilise, bottling). A cider recipe has no hop list, no brewing method, no
boil, no efficiency, no IBU and no colour.

A juice flagged `has_preservatives` is warned about in the editor, on its row
and at the top of the recipe: sorbate or benzoate may keep it from fermenting.

### The estimate

`modules/must.py` works out the must; `recipe_estimates` stores the result in
the recipe's `est_og`, `est_fg` and `est_abv`, as for beer.

- Blend gravity: `SG = 1 + sum(V_i x (SG_i - 1)) / sum(V_i)`, in gravity
  points per litre.
- A weighed row adds its sugar (about 384 gravity points for 1 kg of pure sugar in 1 L,
  scaled by its sugar share) and its own volume: 0.62 L per kg of sugar, 1 L
  per kg of the rest. 1 kg of sugar in 20 L raises it to 20.62 L.
- **FG assumes everything fermentable ferments out**: juice and sugar are
  simple sugars, and a cider normally finishes dry whatever the yeast's
  attenuation, which is not used. FG is 1.000 plus what the non-fermentable
  rows add. Real ciders finish between about 0.996 and 1.002; 1.000 is the
  floor used, so the estimated ABV is slightly low rather than high.
- ABV is `(OG - FG) x 131.25`, the app's standard formula. An OG or FG typed
  on the recipe takes precedence, so a cider planned to stop sweet is entered
  as a target FG.
- Batch size and efficiency do not enter: the juice is the volume.
- There is no estimate without a juice row, or while a fermentable row has no
  amount or strength. A non-fermentable row without a strength is left out.

### Styles

`beer_styles.beverage_type` says what a style describes. Styles imported under
a heading containing "cider" or "perry" are cider styles (the World Beer Cup's
"Cider Styles"); the migration tagged the ones already loaded, and imports and
refreshes tag new ones by the same rule. `GET /beer-styles`,
`/beer-styles/suggest` and `/beer-styles/match-detailed` take
`?beverage_type=`; the style picker and the style matcher send the recipe's
type. A cider is matched on OG, FG and ABV.

**The BJCP 2025 cider styles.** The 16 cider and perry styles of the BJCP 2025
Cider Style Guidelines ship with HoppyBrew as facts only: code, name,
category, the OG, FG and ABV ranges and the address of the style on bjcp.org
(`Services/style_scrapers/data/bjcp_cider_2025.json`, read by
`Services/style_scrapers/bjcp_cider.py`). The guideline text is the BJCP's and
is not in HoppyBrew, in whole or in other words, and is not fetched: the
loader refuses a list entry with any other field, and the style's page shows
the numbers and a link to the description on bjcp.org. To correct a number,
edit the file and refresh.

- They load with the style refresh (the Refresh and Load styles buttons,
  `POST /refresh-beer-styles`, `python -m tools.refresh_beer_styles`, or
  `--source bjcp_cider` alone) under a guideline source of their own,
  "BJCP Cider 2025", apart from "BJCP 2021" and its link backfill. No
  migration inserts them: an existing install gets them on its next refresh.
- This source needs no internet access. A refresh that cannot reach the Brewers
  Association or the World Beer Cup still loads them, and reports the
  download that failed; an unreadable cider list is reported and does not
  stop the downloads.
- A refresh adds what is missing and puts a changed number back. Custom styles
  are not touched.
- Perry is a cider style here (`beverage_type` "cider"): one type, one filter
  entry.
- Ice Perry's OG range is stored as published, 1.030 to 1.170, although its
  minimum is below the style's own FG range.

**The Styles page** (`/beer-styles`) has the All / Beer / Cider filter and the
type badge of the recipe and batch lists, by the same rule: only while the
list holds styles of more than one type, and remembered in the browser. A
type without an IBU or a colour figure shows neither for its styles: not on
the card, in the table (N/A), on the style's page, in the style match of a
recipe or in the batch's style picker. Sorting by a figure puts the styles
without it last, in both directions.

The page has two more ways in:

- **The chart** (the third view, beside cards and table) draws each style's ABV
  and IBU range as a bar, grouped by family, and marks your own recipes (a dot)
  and the shared ones (a diamond) on it. The bars are the guideline's ranges;
  HoppyBrew has no measurements of real beers, so it shows no average or
  spread. A range that ends below its start is treated as missing. While no
  source is chosen it shows one guideline per drink, the one with the most
  numbers. A cider has no IBU column.
- **Find by taste** (`/beer-styles?view=taste&taste=...&kind=...`) goes from a
  taste to a finer one to the styles that have it, each shown once. A choice
  that leads to no installed style is not offered.

The families, the tastes and the list of names that mean one style in different
guidelines are HoppyBrew's own and live in
`services/nuxt3-shadcn/lib/styleFamilies.ts`. A recipe is marked on the style it
is linked to, else on the style of the same name in the guideline shown, else
on the wider style it belongs to; without a sure match it is not marked. A new
style name goes to "Other" until a rule covers it, and
`test/fixtures/styleNamesByFamily.json` lists every known name with its family.

**CSV.** The export of the Styles page has the columns Category, Beverage and
Source URL after the old ones, and the import reads them, so a cider style
exported from one install is a cider style with its category and link in
another. An import that names no beverage falls back on the heading rule
above; an unknown beverage is refused (`POST /beer-styles/bulk-import`
answers 422).

**Matching.** A style is scored on the figures both the recipe and the style
have. The World Beer Cup's cider styles carry an ABV range only (3 to 10 %),
so they are compared on one figure, rated "low confidence" and ranked below
every style whose OG, FG and ABV ranges all hold the recipe. Styles with the
same ranges cannot be told apart by numbers: Fruit Cider and Spiced Cider tie,
and a plain dry cider scores as well in them as in Common Cider.

### BeerXML

Export is beer-only: the format has no juice. `GET /recipes/{id}/export/beerxml`
answers 409 for a cider, and the bulk export leaves ciders out.

## API at a glance

| What | Where |
|---|---|
| The type of a recipe | `beverage_type` on `POST /recipes` (default `beer`); fixed after. `GET /recipes?beverage_type=` |
| The type of a batch | Read-only on every batch answer, taken from the recipe. `GET /batches?beverage_type=` |
| Styles of a type | `GET /beer-styles`, `/beer-styles/suggest`, `/beer-styles/match-detailed` with `?beverage_type=` |
| A step done | `GET`, `POST /batches/{id}/steps`; `DELETE /batches/{id}/steps/{step_id}` |
| What went in at a step | The batch's own rows: `POST /inventory/miscs` (`use` "Must" or "Stabilise"), `POST /inventory/fermentables` (`stage` "Back-sweeten") |
| What was done after fermentation | `finishing` on every batch answer, null for a beer: `stabilised`, `sorbate`, `stabilised_at`, `stabilise_wait_until`, `back_sweetened`, `back_sweetened_at`, `gravity_before`, `gravity_after`, `volume_before_l`, `volume_added_l`, `sweeteners`, `fermented_abv`, `final_abv`, `refermentation_risk`, `warning`, `priming_warning` |
| How much juice for a target | `POST /calculators/back-sweeten` |
| Packaging | `POST /batches/{id}/package`, as for beer; its `warnings` carry the notes above, and an empty ABV stores the final ABV |
| Figures by type | `figures.by_type` and `pipeline[].batches[].beverage_type` of `GET /dashboard/summary` |

## What is built

- The column on recipes, batches and styles, the definitions and their
  contract test, the API fields and list filters.
- A type badge and an All / Beer / Cider filter on the recipe list, the batch
  list and the new-batch form's recipe picker; the choice is remembered per
  list. The badge and the filter only appear while a list holds more than one
  type, so a beer-only install looks as it did. The recipe and batch pages
  show the badge in their heading.
- Cider recipes: the must, additives, the estimate and styles. The new-recipe
  form asks what is being made first.
- Cider batches from the recipe to packaging and conditioning: the Must day
  with its steps, and the pages a beer uses from fermentation on.
- Stabilising, back-sweetening, the fermented and the final ABV, the
  warnings above, and statistics by type.
- Starter ingredients: generic juices, honey, a concentrate, sweeteners and
  the usual additives. A new install has them; an existing install gets them
  with `python -m seeds starter_library`, which adds what is missing and
  changes nothing else.
- Demo data: `python -m seeds demo` (or `HOPPYBREW_DEMO_DATA=true`) adds one
  cider recipe and one cider batch beside the demo beers, stabilised,
  back-sweetened and conditioning in a keg.

Not built:

- Pasteurising, as a step or as a way to stop a sweetened cider fermenting.
- Anything before the juice (milling and pressing apples), and other drinks
  made from a must: mead, wine, perry as its own type.
- A per-keg record of what was sweetened where: the back-sweetening is one
  record for the batch.
- A check of the order of stabilising and sweetening (see Warnings).
- BeerXML export of a cider.

## Adding a type

What a new drink needs, in the order to do it. Cider was added this way, and
its pull requests are the worked example.

1. **The value.** Add it to `BEVERAGE_TYPES` in `Database/enums.py` and to
   the `BeverageTypeName` literal in `Database/Schemas/recipes.py`, and write
   a migration that re-creates the three CHECK constraints
   (`ck_recipes_beverage_type`, `ck_batches_beverage_type`,
   `ck_beer_styles_beverage_type`). `tests/test_beverage_types_contract.py`
   fails until the tuple, the literal and the constraints agree.
2. **The definition, on both sides.** Add the entry to
   `modules/beverage_types.py` (label, whether it starts as wort, its steps)
   and to `lib/beverageTypes.ts` (label, icon, noun, phase names, steps,
   planning cards, figures, ingredient options, cleaning list, schedule
   defaults), and to `tests/fixtures/beverage_types_contract.json`. The two
   contract tests fail while one side lacks a type or a step.
3. **Steps.** A step that only needs "done, when, and maybe a wait" needs no
   code beyond its entry: the Steps API accepts any key the type defines,
   writes its timeline note and the task of its wait, and the step cards are
   drawn from the definition. Build a card of its own only where something
   is measured or added at the step (`components/batch/must/`,
   `components/batch/finishing/` are the examples).
4. **Calculations.** Put a formula on the server (`modules/`), with a route
   under `/calculators/` if a page asks for it before saving and a case in
   `tests/fixtures/calculator_contract.json`. No brewing formula goes into
   the browser; a test scans for them. Where the drink is not made from wort,
   check what `is_wort_based` already switches off (efficiency, bitterness,
   colour, the wort-loss figures).
5. **Recipes.** Decide what the recipe's rows mean for the drink and how the
   estimate reads them (`modules/recipe_estimates.py` dispatches on the
   type), and which styles are its own (`CIDER_STYLE_HEADING_WORDS` in
   `modules/beverage_types.py` is how imported cider styles are tagged, by
   their heading).
6. **Starter ingredients and demo data**, if the drink has ingredients the
   library lacks (`seeds/starter_library_data.py`) and a batch worth showing
   (`seeds/demo.py`).
7. **What stays shared.** Do not copy the fermentation, packaging or
   conditioning pages, the readings, the devices or the batch model: they do
   not depend on the type. Build only where the new drink really differs.
