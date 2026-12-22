# Beverage types

HoppyBrew started as a beer app. A recipe and a batch now each say what they
make in `beverage_type`: `beer` or `cider`. This page describes the design and
what is built so far.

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
| Fermentation | as before | same page; stabilise (optional, 24 h wait) and back-sweeten (optional) are planned, see below |
| Conditioning, Complete | as before | same pages |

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
row goes in; it is for back-sweetening and is not written yet.

**Fermentation, packaging and Conditioning** are the pages a beer uses. For a
cider `as_brewed` holds only OG, FG, ABV and attenuation, the efficiency
figures of `brew_losses` are null, the "where the wort went" card is not
shown, and the carbonation guide does not read the style name as a beer
family. The batch header shows the type badge.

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

### BeerXML

Export is beer-only: the format has no juice. `GET /recipes/{id}/export/beerxml`
answers 409 for a cider, and the bulk export leaves ciders out.

## What is built

Built: the column on recipes and batches, the definitions and their contract
test, the API fields and list filters, a type badge and an All / Beer / Cider
filter on the recipe and batch lists, and the phase names by type. The badge
and the filter only appear while a list holds more than one type, so a
beer-only install looks as it did.

Also built: cider recipes, as described above. The new-recipe form asks what
is being made first. The starter library has generic juices, honey, a
concentrate, sweeteners and the usual additives; an existing install gets
them with `python -m seeds starter_library`, which adds what is missing and
changes nothing else.

Also built: cider batches from the recipe to packaging and conditioning, as
described above.

Planned: stabilising, back-sweetening and final ABV, the warnings that go
with them (a fermentable sweetener in a bottle, re-fermentation), and
statistics split by type. Until then the fermentation chart's ABV line and
the dashboard read a cider's gravities as they read a beer's.

## Adding a type

1. Add the value to `BEVERAGE_TYPES`, to the `BeverageTypeName` literal in
   `Database/Schemas/recipes.py`, and a migration that re-creates the two CHECK
   constraints.
2. Add its entry to `modules/beverage_types.py`, to `lib/beverageTypes.ts` and
   to the contract JSON.
3. Build a step card or a calculation only where the new drink really differs.
