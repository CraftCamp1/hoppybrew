/**
 * The shared recipes as the API answers them, for the specs: the request goes
 * through the real composables to a stand-in `fetch`.
 */
import { vi } from 'vitest'
import type { SharedRecipeDetail, SharedRecipeList, SharePreview } from '@/types/sharedRecipe'

export const LIST = (changes: Partial<SharedRecipeList> = {}): SharedRecipeList => ({
  status: 'fresh',
  message: null,
  fetched_at: '2026-12-20T09:00:00Z',
  total: 2,
  beverage_types: ['beer', 'cider'],
  styles: ['American-Style Pale Ale', 'Common Cider'],
  items: [
    {
      slug: 'backyard-pale-ale', name: 'Backyard Pale Ale', beverage_type: 'beer',
      style: { name: 'American-Style Pale Ale' }, author: 'Sam', licence: 'CC-BY-4.0',
      summary: 'Plain and bright.', brewed: 'yes', date_added: '2026-12-20', tags: [],
      batch_size_l: 20, og: 1.049, fg: 1.011, abv_percent: 5, ibu: 30.4, colour_ebc: 11.3,
    },
    {
      slug: 'orchard-gate', name: 'Orchard Gate', beverage_type: 'cider',
      style: { name: 'Common Cider' }, author: 'Kim', licence: 'CC-BY-4.0',
      summary: 'Soft and round.', brewed: 'not yet', date_added: '2026-12-20', tags: [],
      batch_size_l: 20, og: 1.054, fg: 1, abv_percent: 7.1, ibu: null, colour_ebc: null,
    },
  ],
  ...changes,
})

export const DETAIL = (changes: Partial<SharedRecipeDetail> = {}): SharedRecipeDetail => ({
  status: 'fresh',
  fetched_at: '2026-12-20T09:00:00Z',
  url: 'https://hoppybrew.github.io/recipes/#backyard-pale-ale',
  og: 1.049,
  fg: 1.011,
  recipe: {
    slug: 'backyard-pale-ale', name: 'Backyard Pale Ale', author: 'Sam', licence: 'CC-BY-4.0',
    description: 'Plain and bright.', brewed: 'not yet', style: { name: 'American-Style Pale Ale' },
    tags: ['hoppy'],
    mash: { steps: [{ name: 'Rest', type: 'Infusion', temperature_c: 66, time_min: 60 }] },
    water: { calcium_ppm: 100 },
  },
  preview: {
    id: '', name: 'Backyard Pale Ale', beverage_type: 'beer', type: 'All Grain', batch_size: 20,
    boil_size: 26, boil_time: 60, efficiency: 72, est_og: 1.049, est_fg: 1.011, est_abv: 5, ibu: 30.4,
    est_color: 5.7, fermentables: [{ name: 'Pale ale malt', amount: 4.1 }], hops: [], yeasts: [], miscs: [],
  },
  ...changes,
})

export const PREVIEW = (changes: Partial<SharePreview> = {}): SharePreview => ({
  author: 'Sam', description: 'Bright.', brewed: false, include_notes: false, has_notes: true,
  written_by: null, based_on: null, problems: [], ready: true,
  text: '{\n  "name": "Garden Ale"\n}\n', file_name: 'garden-ale.json',
  form_url: 'https://github.com/hoppybrew/recipes/issues/new?template=share-recipe.yml',
  submit_url: 'https://github.com/hoppybrew/recipes/issues/new?template=share-recipe.yml&recipe=x',
  too_long: false,
  ...changes,
})

export interface Sent {
  method: string
  /** Path and query, without the API's address. */
  path: string
  body: Record<string, unknown> | null
}

/** Answer every request with `answer(sent)`: a body, or `[status, body]`. */
export function answerWith(answer: (sent: Sent) => unknown): Sent[] {
  const log: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const sent: Sent = {
        method: init.method ?? 'GET',
        path: url.replace('http://localhost:8000', ''),
        body: init.body ? JSON.parse(String(init.body)) : null,
      }
      log.push(sent)
      const given = await answer(sent)
      const [status, body] = Array.isArray(given) && typeof given[0] === 'number' ? given : [200, given]
      return { ok: status < 400, status, statusText: '', json: async () => body } as Response
    })
  )
  return log
}
