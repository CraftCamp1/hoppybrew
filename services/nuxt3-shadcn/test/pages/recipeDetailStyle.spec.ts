/**
 * The Style box on the recipe detail page saves the style (#413, T9).
 *
 * `pages/recipes/[id]/index.vue` had a free-text "Style" box bound to `form.style`,
 * and `saveRecipeChanges` sent it as a key called `style`. `RecipePatch` has no
 * such key -- a recipe is linked to a style by `style_id`, and `style` is the
 * relationship the backend resolves from it -- so pydantic dropped it, the
 * request answered 200, and the box showed the old style again after a reload.
 * The same shape #371 fixed on the new-recipe form.
 *
 * What is asserted is the body that actually reaches `fetch`: a `style_id`
 * number and no `style` key at all. Mounting the page rather than calling the
 * function keeps the picker in the test -- the bug was a box wired to the wrong
 * name, and only the rendered form can show that it is wired to the right one.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useRecipes } from '@/composables/useRecipes'
import RecipeDetail from '@/pages/recipes/[id]/index.vue'
import { specGlobals } from '../utils/specGlobals'

// The real `useRecipes`, exposed as the global Nuxt's auto-import makes it --
// the same reasoning `setupTests.ts` gives for `useApi`. The real one on
// purpose: the bug was in the body it builds, so a mock would assert nothing.
specGlobals.useRecipes = useRecipes
specGlobals.useHead = (): void => undefined

// The page imports `useRouter`/`useRoute` from nothing -- it uses the Nuxt
// auto-imports -- but `@/composables/useRecipes` and the ui components pull
// vue-router in, so it still needs to resolve.
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: '/recipes/42', params: { id: '42' }, query: {} }),
}))

// Two children that fetch on their own and have nothing to do with the Style
// box; the real ones only add network noise to the recorded calls.
vi.mock('@/components/recipe/StyleMatchCard.vue', () => ({
  default: { name: 'StyleMatchCard', template: '<div />' },
}))

const STYLES = [
  { id: 42, name: 'American IPA', style_code: '21A' },
  { id: 7, name: 'Czech Pale Lager', style_code: '3A' },
]

const RECIPE = {
  id: 42,
  name: 'Citrus IPA',
  type: 'All Grain',
  brewer: 'Alice',
  batch_size: 20,
  boil_time: 60,
  efficiency: 72,
  notes: 'As brewed in March.',
  style_id: 7,
  style: { id: 7, name: 'Czech Pale Lager', style_code: '3A' },
  hops: [] as unknown[],
  fermentables: [] as unknown[],
  miscs: [] as unknown[],
  yeasts: [] as unknown[],
}

interface Recorded {
  url: string
  method: string
  body: any
}

function installFetch() {
  const recorded: Recorded[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = typeof input === 'string' ? input : String(input)
      const method = (init.method || 'GET').toUpperCase()
      recorded.push({
        url,
        method,
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })

      const payload = url.includes('/beer-styles')
        ? STYLES
        : url.includes('/recipes/42')
          ? RECIPE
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

function patchBody(recorded: Recorded[]) {
  const call = recorded.find((c) => c.method === 'PATCH')
  expect(call, 'no PATCH request was made').toBeTruthy()
  return call!.body
}

// The page is auto-import territory: Nuxt resolves these at build time from
// the components directory, and vitest has no scanner, so each one has to be
// named here or the render throws on an undefined vnode. Stubs rather than the
// real components on purpose -- none of them is the Style box, and several
// fetch on mount.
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

async function mountDetail() {
  wrapper = mount(RecipeDetail, { global: { stubs: STUBS } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  // `plugins/toast.client.ts` provides `$toast` in the app; there are no
  // plugins here, and the page only uses it to say a save failed.
  vi.stubGlobal('useNuxtApp', () => ({
    $toast: { success: vi.fn(), error: vi.fn() },
  }))
  // The page calls `useRoute()` bare, so the global auto-import stub wins over
  // any `vi.mock('vue-router')` -- and that one has empty params, which would
  // make the page fetch `/recipes/undefined`.
  vi.stubGlobal('useRoute', () => ({
    path: '/recipes/42',
    params: { id: '42' },
    query: {},
    fullPath: '/recipes/42',
  }))
  // `useApi` destructures `normalizePath` from `useApiConfig`; the global setup
  // mock omits it, so without this every request throws before it reaches the
  // stubbed `fetch`. Same override `newRecipeInputs.spec.ts` installs.
  specGlobals.useApiConfig = vi.fn(() => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => {
      const withSlash = p.startsWith('/') ? p : `/${p}`
      return withSlash.replace(/^\/api(?=\/|$)/, '') || '/'
    },
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  // `useRecipes` keeps its recipe list in Nuxt's `useState`, which the setup
  // stub makes a module-level map: without this, a recipe cached by one test
  // is still there in the next.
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

describe('the recipe detail Style box', () => {
  it('is a picker over the real styles, not a free-text box', async () => {
    installFetch()
    const page = await mountDetail()

    // Into edit mode: the picker only exists there.
    await page.vm.toggleMode()
    await flushPromises()

    const select = page.find('select#recipe-style')
    expect(select.exists()).toBe(true)
    // No free-text Style input left behind.
    expect(page.find('input#recipe-style').exists()).toBe(false)

    const options = select.findAll('option').map((o) => o.text().trim())
    expect(options).toEqual([
      'No style',
      '21A - American IPA',
      '3A - Czech Pale Lager',
    ])
  })

  it('shows the style the recipe already has as the selected one', async () => {
    installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()

    expect(
      (page.find('select#recipe-style').element as HTMLSelectElement).value
    ).toBe('7')
  })

  it('sends style_id as a number, and never a key called style', async () => {
    const recorded = installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()

    await page.find('select#recipe-style').setValue('42')
    await page.vm.saveRecipeChanges()
    await flushPromises()

    const body = patchBody(recorded)
    expect(body.style_id).toBe(42)
    expect(body).not.toHaveProperty('style')
  })

  it('sends style_id as null when "No style" is chosen', async () => {
    const recorded = installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()

    await page.find('select#recipe-style').setValue('')
    await page.vm.saveRecipeChanges()
    await flushPromises()

    // Null rather than omitted, unlike the new-recipe form: clearing the style
    // of a recipe that has one is something a brewer can mean, and
    // `recipes.style_id` is nullable.
    expect(patchBody(recorded).style_id).toBeNull()
  })

  it('sends only keys RecipePatch declares', async () => {
    const recorded = installFetch()
    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()
    await page.vm.saveRecipeChanges()
    await flushPromises()

    // The inventory pinned on the backend in
    // tests/test_endpoints/test_recipe_patch.py::FRONTEND_KEYS. An undeclared
    // key is a 422 now, so this is what stops a save from being refused in
    // production instead of in CI.
    const DECLARED = [
      'name',
      'type',
      'style_id',
      'batch_size',
      'boil_time',
      'efficiency',
      'og',
      'fg',
      'notes',
    ]
    expect(Object.keys(patchBody(recorded)).sort()).toEqual([...DECLARED].sort())
  })

  it('still saves the rest of the card when the style list cannot be fetched', async () => {
    const recorded: Recorded[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: unknown, init: RequestInit = {}) => {
        const url = typeof input === 'string' ? input : String(input)
        const method = (init.method || 'GET').toUpperCase()
        recorded.push({
          url,
          method,
          body: init.body ? JSON.parse(String(init.body)) : undefined,
        })
        if (url.includes('/beer-styles')) {
          return {
            ok: false,
            status: 500,
            statusText: 'Server Error',
            json: async () => ({ detail: 'boom' }),
          } as unknown as Response
        }
        return {
          ok: true,
          status: 200,
          statusText: 'OK',
          json: async (): Promise<unknown> => (url.includes('/recipes/42') ? RECIPE : []),
        } as unknown as Response
      })
    )

    const page = await mountDetail()
    await page.vm.toggleMode()
    await flushPromises()

    // One option, saying so, instead of a blocked form.
    expect(page.find('select#recipe-style option').text().trim()).toBe(
      'Styles unavailable'
    )

    await page.vm.saveRecipeChanges()
    await flushPromises()
    expect(patchBody(recorded).name).toBe('Citrus IPA')
  })
})
