/**
 * The recipe detail page stops showing things that are not true (T10).
 *
 * Three claims, one page:
 *
 * - **#416** The Description and Source URL boxes are gone. They accepted what
 *   you typed and threw it away: `saveRecipeChanges` never sent either, and
 *   `recipes` has no `description` and no `source` column for them to go to.
 * - **#419** `?edit=1` opens the card in edit mode, which is where the recipe
 *   list's two "Edit" controls now point. The stub editor that used to live at
 *   `/recipes/{id}/edit` is gone.
 * - **#382** A recipe whose `image_url` is a Brewfather storage path shows the
 *   colour glass, not a broken image, and asks for nothing.
 *
 * Plus the render side of **#414**: a column that is NULL reads as a dash, not
 * as 0.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useRecipes } from '@/composables/useRecipes'
import RecipeDetail from '@/pages/recipes/[id]/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useRecipes = useRecipes
specGlobals.useHead = (): void => undefined

const routerReplace = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: routerReplace }),
  useRoute: () => ({ path: '/recipes/42', params: { id: '42' }, query: {} }),
}))

vi.mock('@/components/recipe/StyleMatchCard.vue', () => ({
  default: { name: 'StyleMatchCard', template: '<div />' },
}))

/** A recipe with everything recorded. */
const RECIPE = {
  id: 42,
  name: 'Citrus IPA',
  type: 'All Grain',
  brewer: 'Alice',
  batch_size: 20,
  boil_time: 60,
  efficiency: 72,
  og: 1.058,
  fg: 1.011,
  abv: 6.2,
  ibu: 55,
  est_color: 18,
  notes: 'As brewed in March.',
  style_id: 7,
  style: { id: 7, name: 'Czech Pale Lager', style_code: '3A' },
  hops: [] as unknown[],
  fermentables: [] as unknown[],
  miscs: [] as unknown[],
  yeasts: [] as unknown[],
}

/** A recipe created through the fixed form: unfilled columns are NULL. */
const NOTHING_RECORDED = {
  ...RECIPE,
  batch_size: 20,
  boil_time: 60,
  efficiency: null as number | null,
  og: 1.05,
  fg: null as number | null,
  est_og: null as number | null,
  est_fg: null as number | null,
  abv: null as number | null,
  est_abv: null as number | null,
  ibu: null as number | null,
  est_color: null as number | null,
  color: null as number | null,
}

function installFetch(recipe: any = RECIPE) {
  const recorded: { url: string; method: string; body: any }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      recorded.push({
        url,
        method: (init.method || 'GET').toUpperCase(),
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      const payload = url.includes('/beer-styles')
        ? [{ id: 7, name: 'Czech Pale Lager', style_code: '3A' }]
        : url.includes('/recipes/42')
          ? recipe
          : []
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => payload,
      } as unknown as Response
    })
  )
  return recorded
}

const STUBS = [
  'Icon',
  'BeerGlass',
  'RecipeBlock',
  'StyleBlock',
  'FermentablesBlock',
  'HopsBlock',
  'MiscsBlock',
  'YeastBlock',
  'MashBlock',
  'WaterBlock',
  'FermentationBlock',
  'EquipmentBlock',
  'NotesBlock',
  'NuxtLink',
].reduce<Record<string, any>>((acc, name) => {
  acc[name] = { name, template: '<div />' }
  return acc
}, {})

let wrapper: VueWrapper<any> | null = null

async function mountDetail(query: Record<string, string> = {}) {
  vi.stubGlobal('useRoute', () => ({
    path: '/recipes/42',
    params: { id: '42' },
    query,
    fullPath: '/recipes/42',
  }))
  // The page calls `useRouter()` bare -- the Nuxt auto-import -- so the global
  // stub is what it gets, not the `vi.mock('vue-router')` above. Same reason
  // `useRoute` has to be stubbed globally here.
  vi.stubGlobal('useRouter', () => ({
    push: vi.fn(),
    back: vi.fn(),
    replace: routerReplace,
  }))
  wrapper = mount(RecipeDetail, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  routerReplace.mockClear()
  vi.stubGlobal('useNuxtApp', () => ({
    $toast: { success: vi.fn(), error: vi.fn() },
  }))
  vi.stubGlobal('useRoute', () => ({
    path: '/recipes/42',
    params: { id: '42' },
    query: {},
    fullPath: '/recipes/42',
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
  // A brewer, known already: the page offers a viewer nothing to edit (#638).
  specGlobals.useState<unknown>('current-user', () => null).value = { role: 'brewer' }
  specGlobals.useState<boolean>('current-user-loaded', () => false).value = true
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

describe('#416: the two boxes that threw input away', () => {
  it('renders no Description and no Source URL box in edit mode', async () => {
    installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()

    expect(page.find('#recipe-description').exists()).toBe(false)
    expect(page.find('#recipe-source').exists()).toBe(false)
    // Notes has a column and is saved, so it stays.
    expect(page.find('#recipe-notes').exists()).toBe(true)
  })

  it('sends neither description nor source when saving', async () => {
    // `RecipePatch` has `extra="forbid"` since T9, so sending either would now
    // be a 422 rather than a silent drop.
    const recorded = installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()
    await page.vm.saveRecipeChanges()
    await flushPromises()

    const patch = recorded.find((r) => r.method === 'PATCH')
    expect(patch, 'no PATCH was made').toBeTruthy()
    expect(patch!.body).not.toHaveProperty('description')
    expect(patch!.body).not.toHaveProperty('source')
  })

  it('keeps the keys that do have a column', async () => {
    const recorded = installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()
    await page.vm.saveRecipeChanges()
    await flushPromises()

    const body = recorded.find((r) => r.method === 'PATCH')!.body
    expect(Object.keys(body).sort()).toEqual([
      'batch_size',
      'boil_time',
      'efficiency',
      'fg',
      'name',
      'notes',
      'og',
      'style_id',
      'type',
    ])
  })
})

describe('#419: edit mode from the URL', () => {
  it('starts in view mode without the query', async () => {
    installFetch()
    const page = await mountDetail()
    expect(page.vm.isEditMode).toBe(false)
    expect(page.find('input#recipe-name').exists()).toBe(false)
  })

  it('starts in edit mode with ?edit=1', async () => {
    // Where both of the recipe list's Edit controls now point.
    installFetch()
    const page = await mountDetail({ edit: '1' })

    expect(page.vm.isEditMode).toBe(true)
    // The editor is really on screen, not just the flag.
    expect(page.find('input#recipe-name').exists()).toBe(true)
    expect(page.find('select#recipe-style').exists()).toBe(true)
  })

  it('is populated from the recipe, so edit mode is not an empty form', async () => {
    installFetch()
    const page = await mountDetail({ edit: '1' })

    expect(
      (page.find('input#recipe-name').element as HTMLInputElement).value
    ).toBe('Citrus IPA')
  })

  it('drops the query from the URL when edit mode is left', async () => {
    // Otherwise a reload after Cancel lands back in edit mode.
    installFetch()
    const page = await mountDetail({ edit: '1' })
    await page.vm.toggleMode()
    await flushPromises()

    expect(routerReplace).toHaveBeenCalledWith({
      path: '/recipes/42',
      query: {},
    })
  })
})

describe('#638: a viewer is offered nothing to change', () => {
  const signInAs = (role: string) => {
    specGlobals.useState<unknown>('current-user', () => null).value = { role }
  }

  it('shows a viewer the recipe without the actions menu or the image control', async () => {
    signInAs('viewer')
    installFetch()
    const page = await mountDetail()

    expect(page.text()).toContain('Citrus IPA')
    expect(page.find('[data-testid="recipe-actions-menu"]').exists()).toBe(false)
    expect(page.find('[data-testid="recipe-image-action"]').exists()).toBe(false)
  })

  it('opens ?edit=1 read-only for a viewer', async () => {
    signInAs('viewer')
    installFetch()
    const page = await mountDetail({ edit: '1' })

    expect(page.vm.isEditMode).toBe(false)
    expect(page.find('input#recipe-name').exists()).toBe(false)
  })

  it('still offers a brewer the menu and the image control', async () => {
    installFetch()
    const page = await mountDetail()

    expect(page.find('[data-testid="recipe-actions-menu"]').exists()).toBe(true)
    expect(page.find('[data-testid="recipe-image-action"]').exists()).toBe(true)
  })
})

describe('#382: no broken image', () => {
  it('shows the colour glass for a Brewfather storage path', async () => {
    installFetch({
      ...RECIPE,
      image_url: 'users/QU083H2SrlPM2CcJ7euSwZUaXly2/images/recipes/x/y.jpeg',
    })
    const page = await mountDetail()

    expect(page.find('img[alt="Recipe image"]').exists()).toBe(false)
    expect(page.find('beer-glass').exists() || page.html()).toBeTruthy()
    expect(page.findComponent({ name: 'BeerGlass' }).exists()).toBe(true)
  })

  it('still shows a real uploaded image', async () => {
    installFetch({
      ...RECIPE,
      image_url: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB',
    })
    const page = await mountDetail()

    const img = page.find('img[alt="Recipe image"]')
    expect(img.exists()).toBe(true)
    expect(img.attributes('src')).toContain('data:image/png;base64,')
  })

  it('still shows an image at a local upload path', async () => {
    installFetch({ ...RECIPE, image_url: '/uploads/recipes/42/photo.jpg' })
    const page = await mountDetail()

    expect(page.find('img[alt="Recipe image"]').attributes('src')).toBe(
      '/uploads/recipes/42/photo.jpg'
    )
  })

  it('offers Change rather than Add Image when a path is stored but unusable', async () => {
    // The brewer has to be able to see and replace what is in the column --
    // that is how an unresolvable path gets noticed.
    installFetch({ ...RECIPE, image_url: 'users/abc/images/recipes/x/y.jpeg' })
    const page = await mountDetail()

    expect(page.text()).toContain('Change')
    expect(page.text()).not.toContain('Add Image')
  })

  it('falls back to the colour glass when a URL that looked fine fails to load', async () => {
    // The string test cannot know a pasted URL has gone dead, so the `<img>`'s
    // own error is the net. Without it the brewer saw a broken-image icon.
    const deadUrl = 'https://example.com/gone.jpg'
    installFetch({ ...RECIPE, image_url: deadUrl })
    const page = await mountDetail()

    const img = page.find('img[alt="Recipe image"]')
    expect(img.attributes('src')).toBe(deadUrl)
    await img.trigger('error')

    expect(page.find('img[alt="Recipe image"]').exists()).toBe(false)
    expect(page.findComponent({ name: 'BeerGlass' }).exists()).toBe(true)
  })

  it('does not put a URL that failed back into an <img>, so there is no retry loop', async () => {
    const deadUrl = 'https://example.com/gone.jpg'
    installFetch({ ...RECIPE, image_url: deadUrl })
    const page = await mountDetail()
    await page.find('img[alt="Recipe image"]').trigger('error')

    // A fresh copy of the same recipe (what a save or a refetch produces) must
    // not mount the dead image again: each mount is another request and
    // another error.
    page.vm.recipe = { ...RECIPE, image_url: deadUrl }
    await flushPromises()
    expect(page.find('img[alt="Recipe image"]').exists()).toBe(false)

    // A different image is a different question, and shows straight away.
    page.vm.recipe = { ...RECIPE, image_url: '/uploads/recipes/42/new.jpg' }
    await flushPromises()
    expect(page.find('img[alt="Recipe image"]').attributes('src')).toBe(
      '/uploads/recipes/42/new.jpg'
    )
  })

  it('does not rewrite image_url', async () => {
    // Importing those photos later has to stay possible, so the stored path is
    // left exactly as it is.
    const brewfatherPath = 'users/abc/images/recipes/x/y.jpeg'
    const recorded = installFetch({ ...RECIPE, image_url: brewfatherPath })
    const page = await mountDetail()

    expect(page.vm.recipe.image_url).toBe(brewfatherPath)
    // No write of any kind happened just by looking at the page.
    expect(recorded.every((r) => r.method === 'GET')).toBe(true)
  })
})

describe('#414: a NULL column reads as a dash, never as 0', () => {
  it('shows a dash for every vital nobody recorded', async () => {
    installFetch(NOTHING_RECORDED)
    const page = await mountDetail()
    const text = page.text()

    // The four that used to come back as 0.000 / 0 / 0.0%.
    expect(text, 'FG rendered as a number').not.toContain('0.000')
    expect(text, 'ABV rendered as 0.0%').not.toContain('0.0%')
    expect(text).toContain('--')
  })

  it('still shows the numbers that were recorded', async () => {
    installFetch(NOTHING_RECORDED)
    const page = await mountDetail()
    const text = page.text()

    expect(text).toContain('1.050') // the OG that was entered
    expect(text).toContain('20') // batch size
    expect(text).toContain('60') // boil time
  })
})

describe('#422: a stored 0 reads as 0 on both cards, and NULL as a dash', () => {
  /** Measured zeros, as the importer left them on six live recipes (#421). */
  const STORED_ZEROS = {
    ...RECIPE,
    batch_size: 0,
    boil_time: 0,
    efficiency: 0,
    abv: 0,
    est_abv: null as number | null,
    ibu: 0,
    est_color: 0,
    color: null as number | null,
  }
  /** The same columns with nothing in them. */
  const STORED_NULLS = {
    ...RECIPE,
    batch_size: null as number | null,
    boil_time: null as number | null,
    efficiency: null as number | null,
    abv: null as number | null,
    est_abv: null as number | null,
    ibu: null as number | null,
    est_color: null as number | null,
    color: null as number | null,
  }

  /** A "label over value" tile from the Brew Parameters card, whitespace removed. */
  const brewParameter = (page: VueWrapper<any>, label: string) =>
    page
      .findAll('div.space-y-1')
      .find((tile) => tile.text().startsWith(label))!
      .text()
      .replace(/\s+/g, '')
  /** A "value over label" tile from the Vital Statistics card. */
  const vital = (page: VueWrapper<any>, label: string) =>
    page
      .findAll('div.text-center')
      .find((tile) => tile.text().endsWith(label))!
      .text()
      .replace(/\s+/g, '')

  it('shows a stored 0 as 0 in Brew Parameters, where it used to be a dash', async () => {
    installFetch(STORED_ZEROS)
    const page = await mountDetail()

    expect(brewParameter(page, 'Batch Size')).toBe('BatchSize0L')
    expect(brewParameter(page, 'Boil Time')).toBe('BoilTime0min')
    expect(brewParameter(page, 'Efficiency')).toBe('Efficiency0%')
    expect(brewParameter(page, 'Color')).toBe('Color0EBC')
  })

  it('shows the same stored 0 as 0 in Vital Statistics', async () => {
    installFetch(STORED_ZEROS)
    const page = await mountDetail()

    expect(vital(page, 'ABV')).toBe('0.0%ABV')
    expect(vital(page, 'IBU')).toBe('0IBU')
    expect(vital(page, 'EBC')).toBe('0EBC')
  })

  it('shows NULL as a dash on both cards', async () => {
    installFetch(STORED_NULLS)
    const page = await mountDetail()

    // A plain "--" with no unit after it (fresh-install test).
    expect(brewParameter(page, 'Batch Size')).toBe('BatchSize--')
    expect(brewParameter(page, 'Boil Time')).toBe('BoilTime--')
    expect(brewParameter(page, 'Efficiency')).toBe('Efficiency--')
    expect(brewParameter(page, 'Color')).toBe('Color--')
    // No "%" after a dash: "--%" read as a figure (fresh-install test).
    expect(vital(page, 'ABV')).toBe('--ABV')
    expect(vital(page, 'IBU')).toBe('--IBU')
    expect(vital(page, 'EBC')).toBe('--EBC')
  })

  it('shows the stored SRM colour in EBC on both cards (#427)', async () => {
    // `est_color` is SRM (Brewfather's recipe colour, BeerXML's EST_COLOR):
    // a black IPA's 24.6 is 48 EBC, not the "25 EBC" these cards used to say.
    installFetch({ ...RECIPE, est_color: 24.6 })
    const page = await mountDetail()

    expect(brewParameter(page, 'Color')).toBe('Color48EBC')
    expect(vital(page, 'EBC')).toBe('48EBC')
  })

  it('still shows a recorded number as it is stored', async () => {
    installFetch({ ...RECIPE, batch_size: 20.5 })
    const page = await mountDetail()

    expect(brewParameter(page, 'Batch Size')).toBe('BatchSize20.5L')
    expect(vital(page, 'ABV')).toBe('6.2%ABV')
    expect(vital(page, 'IBU')).toBe('55IBU')
  })

  // The same three recipes as the recipe list's spec: the two pages agree.
  it('shows the stated ABV before the estimated one', async () => {
    installFetch({ ...RECIPE, abv: 6.2, est_abv: 5.4 })
    const page = await mountDetail()

    expect(vital(page, 'ABV')).toBe('6.2%ABV')
  })

  it('falls back to the estimated ABV when none is stated', async () => {
    installFetch({ ...RECIPE, abv: null, est_abv: 5.8 })
    const page = await mountDetail()

    expect(vital(page, 'ABV')).toBe('5.8%ABV')
  })
})
