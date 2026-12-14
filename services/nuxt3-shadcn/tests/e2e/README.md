# End-to-end tests

Playwright drives the app the way it is deployed: one origin, where FastAPI
answers `/api/**` and serves the generated SPA for every other path. The specs
use a real backend and a real database. They sign in once, through the login
form, and every spec starts from that session.

The route smoke sweep (`tests/smoke/`, `yarn test:smoke`) is a different suite:
no backend, every page, nothing about content. This one asks whether the things
a brewer does still work.

**The specs create and delete records. Only ever run them against a throwaway
backend.**

## Layout

```
tests/e2e/
├── auth.setup.ts          signs in once and saves the session ("setup" project)
├── fixtures/
│   ├── test.ts            the `test` every spec imports: adds `api`, plus
│   │                      createRecipe / createBatch / createEquipment / unique
│   ├── session.ts         where the saved session lives, and the token in it
│   ├── mockApi.ts         answers ONE list endpoint with a fixed list
│   ├── testData.ts        those fixed lists
│   └── beerxml.ts         BeerXML files for the import specs
└── specs/
    ├── auth.spec.ts                  sign in, wrong password, sign out, the guard
    ├── navigation.spec.ts            landing page and sidebar
    ├── recipes.spec.ts               recipe list over a fixed list (mocked GET)
    ├── recipe-management.spec.ts     create, read, search, clone, edit, delete
    ├── batch-workflow.spec.ts        create, brew day, fermentation, readings,
    │                                 delete, archive, timeline
    ├── profile-configuration.spec.ts water, mash and equipment profiles
    ├── equipment.spec.ts             equipment cards over a fixed list (mocked)
    ├── beerxml-import.spec.ts        importing recipes from a file
    ├── inventory.spec.ts             Manage Inventory, low stock, stock count
    ├── settings-users.spec.ts        Reset to Defaults, a refused device or
    │                                 Deactivate, /auth/me on .local (#568)
    └── preferences-accounts.spec.ts  a viewer then an admin on one browser,
                                      a refused preferences save (#660)
```

## Running it

On a machine where a browser cannot start, or where nothing should be
installed, from the repository root:

```bash
cd services/nuxt3-shadcn && yarn install --frozen-lockfile && cd ../..
scripts/e2e-docker.sh                        # the whole suite
scripts/e2e-docker.sh specs/batch-workflow   # one spec
scripts/e2e-docker.sh --repeat-each=3        # any `playwright test` argument
```

It builds the app image from the checkout, starts it with an empty PostgreSQL,
runs the suite in the Playwright image, and removes all three. No port is
published.

Against a backend the suite starts itself (what the **Frontend E2E** job in
`pr-validation.yml` does). Needs the backend's Python requirements, and a
PostgreSQL server with an empty database called `hoppybrew_e2e`:

```bash
yarn generate
npx playwright install chromium
E2E_DATABASE_PASSWORD=... yarn test:e2e --project=chromium
```

Against an app that is already running:

```bash
PLAYWRIGHT_BASE_URL=http://host:port E2E_USERNAME=... E2E_PASSWORD=... \
  yarn test:e2e --project=chromium
```

`playwright.config.ts` documents every variable. After a failure,
`yarn test:e2e:report` opens the HTML report; traces and screenshots are in
`test-results/`.

## Writing a spec

- Import `test` and `expect` from `../fixtures/test`, not from
  `@playwright/test`. The session is already there; do not sign in.
- Put the records a test needs into the backend with `api` before the browser
  looks at them, and give each a name from `unique(...)`. Specs run in parallel
  against one database, and the suite has to be able to run twice against the
  same one, so never rely on a record another test made or on a count.
- Assert unconditionally. `if (await x.isVisible()) { expect(...) }` passes when
  the page is broken, which is how most of the previous suite passed while
  looking at the sign-in page.
- A route mock must match an API path, never a page path. `**/recipes*` also
  matches the page at `/recipes`, and the browser then shows the JSON fixture
  instead of the app. Use `mockApi.ts`'s exact-pathname matcher.
- Wait for the thing that tells you the page is ready (a response, a heading),
  never for a number of milliseconds.
- A test that fails because the app is wrong is marked `test.fixme` with a
  comment naming the cause, not deleted and not loosened until it passes.

## Known gaps

None. The three specs that were `test.fixme` (Delete Batch on the batch page,
"Start from Scratch" in the mash template chooser, a BeerXML fermentable
without `NOTES`) run again since #500 fixed the app (9 Dec 2026).
