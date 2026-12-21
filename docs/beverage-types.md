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
| Label and process steps (key, phase, optional, wait) | `services/backend/modules/beverage_types.py` |
| Label, icon, phase names, steps, which planning cards and figures show, ingredient options | `services/nuxt3-shadcn/lib/beverageTypes.ts` |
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
| Fermentation | as before | same page, plus stabilise (optional, 24 h wait) and back-sweeten (optional); both also reachable from Conditioning |
| Conditioning, Complete | as before | same pages |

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

A batch cannot be started from a cider recipe in the app yet (`brewable:
false` in the frontend definition); the API does not refuse it. Planned, in
order:

1. Cider batches up to packaging: planning cards by type, the Must workflow,
   recorded steps with their waits.
2. Stabilising, back-sweetening and final ABV, the related warnings, and
   statistics split by type.

## Adding a type

1. Add the value to `BEVERAGE_TYPES`, to the `BeverageTypeName` literal in
   `Database/Schemas/recipes.py`, and a migration that re-creates the two CHECK
   constraints.
2. Add its entry to `modules/beverage_types.py`, to `lib/beverageTypes.ts` and
   to the contract JSON.
3. Build a step card or a calculation only where the new drink really differs.
