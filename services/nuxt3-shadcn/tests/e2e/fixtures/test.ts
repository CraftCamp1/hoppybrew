/**
 * The `test` every spec imports.
 *
 * Adds one thing to Playwright's own: `api`, a request context that carries
 * the bearer token the setup project signed in with. Specs use it to put the
 * records they need into the backend before the browser looks at them, so a
 * test about deleting a recipe does not first have to click one into
 * existence.
 *
 * Everything a spec creates gets a name nobody else uses (`unique`), which is
 * what lets the specs run in parallel against one database and lets the suite
 * run twice against the same database.
 */
import {
  test as base,
  expect,
  type APIRequestContext,
  type APIResponse,
} from '@playwright/test'
import { savedToken } from './session'

export { expect }

/** `Vienna Lager 4f9k2c`: a name that exists once, however often this runs. */
export const unique = (label: string): string =>
  `${label} ${Math.random().toString(36).slice(2, 8)}`

const created = async <T>(response: APIResponse, what: string): Promise<T> => {
  expect(
    response.ok(),
    `${what}: ${response.status()} ${await response.text()}`
  ).toBeTruthy()
  return (await response.json()) as T
}

export interface SeededRecipe {
  id: number
  name: string
}

export interface SeededBatch {
  id: number
  batch_name: string
  recipe_id: number
}

export interface SeededEquipment {
  id: number
  name: string
}

/** An all-grain recipe with one fermentable, one hop and one yeast. */
export const createRecipe = (
  api: APIRequestContext,
  overrides: Record<string, unknown> = {}
): Promise<SeededRecipe> =>
  api
    .post('/api/recipes', {
      data: {
        name: unique('E2E Pale Ale'),
        type: 'All Grain',
        brewer: 'E2E Brewer',
        batch_size: 20,
        boil_size: 25,
        boil_time: 60,
        efficiency: 72,
        og: 1.052,
        fg: 1.011,
        abv: 5.4,
        ibu: 35,
        est_color: 14,
        notes: 'Seeded by the e2e suite.',
        fermentables: [
          { name: 'Maris Otter', type: 'Grain', amount: 4.5, yield_: 81, color: 5 },
        ],
        hops: [{ name: 'East Kent Goldings', alpha: 5.5, amount: 40, use: 'Boil', time: 60 }],
        yeasts: [{ name: 'Nottingham', type: 'Ale', form: 'Dry', attenuation: 77 }],
        miscs: [],
        ...overrides,
      },
    })
    .then((response) => created<SeededRecipe>(response, 'create recipe'))

/** A batch in planning, brewed from `recipeId`. */
export const createBatch = (
  api: APIRequestContext,
  recipeId: number,
  overrides: Record<string, unknown> = {}
): Promise<SeededBatch> =>
  api
    .post('/api/batches', {
      data: {
        recipe_id: recipeId,
        batch_name: unique('E2E Batch'),
        batch_number: 1,
        batch_size: 20,
        brewer: 'E2E Brewer',
        brew_date: new Date().toISOString().slice(0, 10) + 'T00:00:00',
        ...overrides,
      },
    })
    .then((response) => created<SeededBatch>(response, 'create batch'))

export const createEquipment = (
  api: APIRequestContext,
  overrides: Record<string, unknown> = {}
): Promise<SeededEquipment> =>
  api
    .post('/api/equipment-profiles', {
      data: {
        name: unique('E2E Kettle'),
        max_volume: 35,
        tun_volume: 30,
        trub_chiller_loss: 1.5,
        evap_rate: 10,
        brewhouse_efficiency: 72,
        ...overrides,
      },
    })
    .then((response) => created<SeededEquipment>(response, 'create equipment'))

export const test = base.extend<object, { api: APIRequestContext }>({
  api: [
    async ({ playwright }, use, workerInfo) => {
      const api = await playwright.request.newContext({
        baseURL: workerInfo.project.use.baseURL,
        extraHTTPHeaders: {
          Authorization: `Bearer ${savedToken()}`,
          // One connection per call. A kept-alive one that sits idle while
          // the browser works is closed by uvicorn after 5 s, and a request
          // sent into it at that moment dies with ECONNRESET.
          Connection: 'close',
        },
      })
      await use(api)
      await api.dispose()
    },
    { scope: 'worker' },
  ],
})
