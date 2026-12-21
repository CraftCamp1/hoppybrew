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

## What is built

Built: the column on recipes and batches, the definitions and their contract
test, the API fields and list filters, a type badge and an All / Beer / Cider
filter on the recipe and batch lists, and the phase names by type. The badge
and the filter only appear while a list holds more than one type, so a
beer-only install looks as it did.

Cider cannot be created in the app yet (`creatable: false` in the frontend
definition). Planned, in order:

1. Cider recipes: juice as a fermentable measured in litres with its gravity,
   additives and sweeteners, the must gravity estimate, cider styles.
2. Cider batches up to packaging: planning cards by type, the Must workflow,
   recorded steps with their waits.
3. Stabilising, back-sweetening and final ABV, the related warnings, and
   statistics split by type.

BeerXML export will stay beer-only: the format has no juice.

## Adding a type

1. Add the value to `BEVERAGE_TYPES`, to the `BeverageTypeName` literal in
   `Database/Schemas/recipes.py`, and a migration that re-creates the two CHECK
   constraints.
2. Add its entry to `modules/beverage_types.py`, to `lib/beverageTypes.ts` and
   to the contract JSON.
3. Build a step card or a calculation only where the new drink really differs.
