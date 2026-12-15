/**
 * The recipe list stops sending the brewer nowhere, and stops asking for
 * images that are not there (#419, #382, T10).
 *
 * Both "Edit" controls on this page pushed `/recipes/{id}/edit`, which rendered
 * the recipe *detail* page in view mode -- the editor there was a child route
 * of a parent with no `<NuxtPage />` and never mounted. They now open the
 * detail card's own edit mode with `?edit=1`.
 *
 * And the thumbnail: 31 of the 70 recipes carry a Brewfather storage path in
 * `image_url`, so this list used to fire 31 requests that all 404 and then fall
 * back to the BeerGlass via `@error`. Now the fallback is decided from the
 * string and no request is made.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useRecipes } from '@/composables/useRecipes'
import { useViewMode } from '@/composables/useViewMode'
import { RECIPE_DETAIL_TYPES } from '@/composables/recipeDetail'
import RecipeList from '@/pages/recipes/index.vue'
import legacyRecipeEdit from '@/middleware/legacy-recipe-edit.global'
import { specGlobals } from '../utils/specGlobals'

// The real composables, exposed as the global Nuxt's auto-import makes them --
// the same reasoning `setupTests.ts` gives for `useApi`.
specGlobals.useRecipes = useRecipes
specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

const routerPush = vi.fn()

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: routerPush, back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/recipes', params: {}, query: {} }),
}))

const RECIPES = [
  {
    id: 1,
    name: 'Brewfather Import',
    type: 'All Grain',
    // Verbatim shape from the live dump: the 31 rows that 404.
    image_url: 'users/QU083H2SrlPM2CcJ7euSwZUaXly2/images/recipes/x/y.jpeg',
    est_color: 12,
    est_abv: 5.5,
    ibu: 30,
    est_og: 1.05,
    batch_size: 20,
  },
  {
    id: 2,
    name: 'Real Upload',
    type: 'All Grain',
    image_url: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB',
    est_color: 8,
    est_abv: 4.8,
    ibu: 20,
    est_og: 1.044,
    batch_size: 20,
  },
  {
    id: 3,
    name: 'Nothing Recorded',
    type: 'All Grain',
    image_url: null as string | null,
    // The render side of #414: NULL vitals, which must read as a dash.
    est_color: null as number | null,
    est_abv: null as number | null,
    abv: null as number | null,
    ibu: null as number | null,
    est_og: null as number | null,
    batch_size: null as number | null,
  },
]

function installFetch(recipes: any[] = RECIPES) {
  const recorded: { url: string; method: string }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      recorded.push({ url, method: (init.method || 'GET').toUpperCase() })
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => (url.includes('/recipes') ? recipes : []),
      } as unknown as Response
    })
  )
  return recorded
}

// The per-recipe actions live in a shadcn/radix-vue dropdown, whose content is
// teleported and only mounted once the menu is open. Stubbed to render its slot
// inline so the "Edit Recipe" item is in the DOM and clickable -- the point of
// the test is where that click goes.
const STUBS: Record<string, any> = {
  Icon: { name: 'Icon', template: '<div />' },
  BeerGlass: { name: 'BeerGlass', template: '<div />' },
  NuxtLink: { name: 'NuxtLink', props: ['to'], template: '<a><slot /></a>' },
  DropdownMenu: { name: 'DropdownMenu', template: '<div><slot /></div>' },
  DropdownMenuTrigger: {
    name: 'DropdownMenuTrigger',
    template: '<div><slot /></div>',
  },
  DropdownMenuContent: {
    name: 'DropdownMenuContent',
    template: '<div><slot /></div>',
  },
  DropdownMenuItem: {
    name: 'DropdownMenuItem',
    template: '<button class="menuitem"><slot /></button>',
  },
  DropdownMenuSeparator: { name: 'DropdownMenuSeparator', template: '<hr />' },
}

let wrapper: VueWrapper<any> | null = null

/**
 * Mount the list in `mode`.
 *
 * The view mode is stated on every mount rather than left to default, because
 * `useViewMode` persists the brewer's choice -- so a test that switches to
 * cards would otherwise hand card view to the next test and there would be no
 * table rows to find.
 */
async function mountList(mode: 'table' | 'cards' = 'table') {
  vi.stubGlobal('useRouter', () => ({
    push: routerPush,
    back: vi.fn(),
    replace: vi.fn(),
  }))
  wrapper = mount(RecipeList, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  wrapper.vm.viewMode = mode
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  routerPush.mockClear()
  vi.stubGlobal('useNuxtApp', () => ({
    $toast: { success: vi.fn(), error: vi.fn() },
  }))
  vi.stubGlobal('useRoute', () => ({
    path: '/recipes',
    params: {},
    query: {},
    fullPath: '/recipes',
  }))
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => {
      const withSlash = p.startsWith('/') ? p : `/${p}`
      return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
    },
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  specGlobals.clearNuxtState?.()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('#382: the list asks for no image that is not there', () => {
  it('renders no img for a Brewfather storage path', async () => {
    installFetch()
    const page = await mountList()

    const sources = page.findAll('img').map((i) => i.attributes('src'))
    // Not one of them is the path that 404s -- so no request, no log entry.
    expect(sources.some((s) => s?.includes('users/'))).toBe(false)
  })

  it('still renders the real uploaded image', async () => {
    installFetch()
    const page = await mountList()

    const sources = page.findAll('img').map((i) => i.attributes('src'))
    expect(sources.some((s) => s?.startsWith('data:image/png'))).toBe(true)
  })

  it('renders exactly one img for the three recipes', async () => {
    // One usable image among them; the other two get the BeerGlass.
    installFetch()
    const page = await mountList()

    expect(page.findAll('img').length).toBe(1)
  })

  it('swaps an image that fails to load for the BeerGlass, once', async () => {
    // The string test cannot know a pasted URL has gone dead, so the `<img>`'s
    // own error is the net. The failed URL is remembered, so the `<img>` is
    // removed for good rather than mounted again into another failing request.
    installFetch()
    const page = await mountList()
    const glassesBefore = page.findAllComponents({ name: 'BeerGlass' }).length

    await page.find('img').trigger('error')
    await flushPromises()

    expect(page.findAll('img').length).toBe(0)
    expect(page.findAllComponents({ name: 'BeerGlass' }).length).toBe(
      glassesBefore + 1
    )
  })

  it('fetches the recipe list and nothing else', async () => {
    // The point of deciding from the string: no request per thumbnail.
    const recorded = installFetch()
    await mountList()

    expect(recorded.every((r) => r.url.includes('/recipes'))).toBe(true)
    expect(recorded.every((r) => r.method === 'GET')).toBe(true)
  })
})

describe('#419: both Edit controls open the detail card in edit mode', () => {
  it('sends the dropdown item to ?edit=1', async () => {
    installFetch()
    const page = await mountList()

    const items = page
      .findAll('.menuitem')
      .filter((n) => /Edit Recipe/.test(n.text()))
    // One per recipe.
    expect(items.length).toBe(RECIPES.length)
    await items[0].trigger('click')

    // The first row is "Brewfather Import", id 1 (the list sorts by name).
    expect(routerPush).toHaveBeenCalledWith('/recipes/1?edit=1')
  })

  it('sends the card-view Edit button to ?edit=1 as well', async () => {
    installFetch()
    // Card view, where the second Edit control lives.
    const page = await mountList('cards')

    const cardEdits = page
      .findAll('button')
      .filter((b) => b.html().includes('lucide:pencil'))
    expect(cardEdits.length, 'no card Edit button found').toBeGreaterThan(0)
    await cardEdits[0].trigger('click')

    expect(routerPush).toHaveBeenCalledWith('/recipes/1?edit=1')
  })

  it('never routes to the deleted stub editor', async () => {
    // The whole page: no control anywhere still points at /edit.
    installFetch()
    const page = await mountList()

    const clickables = [...page.findAll('button'), ...page.findAll('a')]
    for (const node of clickables) {
      await node.trigger('click')
    }
    for (const call of routerPush.mock.calls) {
      expect(String(call[0]), 'a control still pushes the stub route').not.toMatch(
        /\/edit$/
      )
    }
  })
})

describe('#414: the list renders a NULL vital as a dash', () => {
  it('shows no invented zero for the recipe with nothing recorded', async () => {
    installFetch()
    const page = await mountList()

    const row = page
      .findAll('tr')
      .find((r) => r.text().includes('Nothing Recorded'))
    expect(row, 'the row is missing').toBeTruthy()
    // `formatNumber` renders null as an em dash.
    expect(row!.text()).toContain('—')
    expect(row!.text()).not.toMatch(/\b0\.0\b/)
  })
})

describe('#422: the list renders a stored 0 as 0, and NULL as a dash', () => {
  const ZEROS = {
    id: 4,
    name: 'Stored Zeros',
    type: 'All Grain',
    image_url: null as string | null,
    // A real 0 in each vital, as the importer left on six live recipes. The
    // fallback column is filled in so that skipping the 0 would show. For ABV
    // the first column read is `abv` and the fallback `est_abv`, as on the
    // recipe page (see `recipeDisplayAbv`).
    abv: 0,
    est_abv: 5.1,
    ibu: 0,
    est_color: 0,
    est_og: 1.05,
    batch_size: 0,
  }

  const cells = (page: VueWrapper<any>, name: string) =>
    page
      .findAll('tr')
      .find((r) => r.text().includes(name))!
      .findAll('td')
      .map((td) => td.text().replace(/\s+/g, ' '))

  it('shows 0 for every vital that is stored as 0', async () => {
    installFetch([ZEROS])
    const page = await mountList()
    const row = cells(page, 'Stored Zeros')

    expect(row).toContain('0 L')
    // Not 5.1: a stored 0 is an answer, not a reason to look elsewhere.
    expect(row).toContain('0.0%')
    // IBU and colour, each a bare 0 in its own cell.
    expect(row.filter((cell) => cell === '0')).toHaveLength(2)
  })

  it('shows the same 0 in card view', async () => {
    installFetch([ZEROS])
    const page = await mountList('cards')

    const text = page.text().replace(/\s+/g, '')
    // The four tiles of the card, run together: ABV, IBU, EBC, OG.
    expect(text).toContain('ABV0.0%IBU0EBC0OG1.050')
  })

  it('shows the stored SRM colour in EBC, in the table and on the card (#427)', async () => {
    // `est_color` is SRM; 24.6 SRM is 48 EBC, which the "EBC" tile and
    // column used to show as 25.
    const blackIpa = { ...ZEROS, name: 'Black IPA', est_color: 24.6, ibu: 60 }
    installFetch([blackIpa])
    const table = await mountList()
    expect(cells(table, 'Black IPA')).toContain('48')

    installFetch([blackIpa])
    const cards = await mountList('cards')
    expect(cards.text().replace(/\s+/g, '')).toContain('IBU60EBC48OG')
  })

  it('shows a dash, not 0, where the same vitals are NULL', async () => {
    installFetch()
    const page = await mountList()
    const row = cells(page, 'Nothing Recorded')

    expect(row).toContain('— L')
    expect(row).toContain('—%')
    expect(row).not.toContain('0')
    expect(row).not.toContain('0 L')
  })
})

describe('the list shows the ABV the recipe page shows', () => {
  /**
   * The list read `est_abv` before `abv`, the recipe page `abv` before
   * `est_abv`: a recipe whose two figures differ was one strength in the list
   * and another when opened. Both now use `recipeDisplayAbv`.
   */
  const STATED = {
    id: 5,
    name: 'Stated And Estimated',
    type: 'All Grain',
    image_url: null as string | null,
    abv: 6.2,
    est_abv: 5.4,
    ibu: 40,
    est_color: 10,
    est_og: 1.058,
    batch_size: 20,
  }
  const ESTIMATED_ONLY = {
    ...STATED,
    id: 6,
    name: 'Estimated Only',
    abv: null as number | null,
    est_abv: 5.8,
  }
  const NEITHER = {
    ...STATED,
    id: 7,
    name: 'No Strength',
    abv: null as number | null,
    est_abv: null as number | null,
  }

  const abvCell = (page: VueWrapper<any>, name: string) =>
    page
      .findAll('tr')
      .find((r) => r.text().includes(name))!
      .findAll('td')
      .map((td) => td.text().replace(/\s+/g, ' '))
      .find((cell) => cell.endsWith('%'))

  it('shows the stated ABV when the recipe has both', async () => {
    installFetch([STATED, ESTIMATED_ONLY, NEITHER])
    const page = await mountList()

    expect(abvCell(page, 'Stated And Estimated')).toBe('6.2%')
  })

  it('falls back to the estimate, then to a dash', async () => {
    installFetch([STATED, ESTIMATED_ONLY, NEITHER])
    const page = await mountList()

    expect(abvCell(page, 'Estimated Only')).toBe('5.8%')
    expect(abvCell(page, 'No Strength')).toBe('—%')
  })

  it('shows the same figure in card view', async () => {
    installFetch([STATED])
    const page = await mountList('cards')

    expect(page.text().replace(/\s+/g, '')).toContain('ABV6.2%')
  })

  it('averages and sorts by the figure it shows', async () => {
    installFetch([STATED, ESTIMATED_ONLY, NEITHER])
    const page = await mountList()

    // (6.2 + 5.8 + 0) / 3, not the (5.4 + 5.8 + 0) / 3 of the old order --
    // which also sorted "Estimated Only" (5.8) above the 6.2 recipe it read
    // as 5.4.
    expect(page.vm.stats.avgAbv).toBeCloseTo(4, 6)

    page.vm.sortBy = 'abv'
    page.vm.sortOrder = 'desc'
    await flushPromises()
    const names = page
      .findAll('tbody tr')
      .map((row) => row.findAll('td')[1]?.text() ?? row.text())
      .join(' | ')
    expect(names.indexOf('Stated And Estimated')).toBeLessThan(
      names.indexOf('Estimated Only')
    )
    expect(names.indexOf('Estimated Only')).toBeLessThan(
      names.indexOf('No Strength')
    )
  })
})

describe('#419: the old /recipes/{id}/edit link still lands somewhere', () => {
  /** Run the global middleware against a path, returning what it redirected to. */
  function visit(path: string, query: Record<string, string> = {}) {
    const navigateTo = vi.fn()
    vi.stubGlobal('navigateTo', navigateTo)
    // Route middleware is called `(to, from)`; only `to` is read here.
    legacyRecipeEdit({ path, query } as any, { path: '/' } as any)
    return navigateTo.mock.calls[0]
  }

  it('redirects the old editor path to the detail card in edit mode', async () => {
    expect(visit('/recipes/42/edit')).toEqual([
      { path: '/recipes/42', query: { edit: '1' } },
      // `replace`, so Back goes where the brewer came from rather than
      // bouncing off this route again.
      { replace: true },
    ])
  })

  it('redirects with a trailing slash too', async () => {
    expect(visit('/recipes/42/edit/')?.[0]).toEqual({
      path: '/recipes/42',
      query: { edit: '1' },
    })
  })

  it('keeps any other query the old link carried', async () => {
    expect(visit('/recipes/42/edit', { from: 'calendar' })?.[0]).toEqual({
      path: '/recipes/42',
      query: { from: 'calendar', edit: '1' },
    })
  })

  it('leaves every other route alone', async () => {
    // A global middleware runs on every navigation in the app, so the paths it
    // does *not* touch matter as much as the one it does.
    for (const path of [
      '/recipes',
      '/recipes/42',
      '/recipes/newRecipe',
      '/recipes/42/edit/extra',
      '/batches/42/edit',
      '/',
    ]) {
      expect(visit(path), `${path} was redirected`).toBeUndefined()
    }
  })
})

describe('the type filter offers the four types the forms write', () => {
  it('is the create and edit forms\' list, BIAB included', async () => {
    installFetch([])
    const page = await mountList()
    expect(page.vm.recipeTypes).toEqual(RECIPE_DETAIL_TYPES)
    expect(page.vm.recipeTypes).toContain('BIAB')
  })
})
