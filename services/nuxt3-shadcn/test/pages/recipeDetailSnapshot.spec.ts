/**
 * A brewed snapshot opens read-only on the recipe page (#552).
 *
 * A batch's "View Recipe" opens its `is_batch` copy on the ordinary recipe
 * page. Since #545 the API answers every write to that copy with a 409, so
 * the page stops offering them: no edit mode (and so no stock-link controls),
 * no image or owner change, and a banner that says which batch it was brewed
 * in and links back to the batch and to the recipe it came from.
 */

import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { useRecipes } from '@/composables/useRecipes'
import RecipeDetail from '@/pages/recipes/[id]/index.vue'
import type { BrewedBatchRef } from '@/types/recipe'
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

const HOP = { id: 5, name: 'Magnum', amount: 12, alpha: 12, use: 'Boil', time: 60 }

const RECIPE = {
  id: 42,
  name: 'Citrus IPA',
  type: 'All Grain',
  batch_size: 20,
  boil_time: 60,
  efficiency: 72,
  is_batch: false,
  origin_recipe_id: null as number | null,
  brewed_batch: null as BrewedBatchRef | null,
  hops: [HOP],
  fermentables: [] as unknown[],
  miscs: [] as unknown[],
  yeasts: [] as unknown[],
}

const SNAPSHOT = {
  ...RECIPE,
  is_batch: true,
  origin_recipe_id: 9,
  brewed_batch: { id: 31, batch_name: 'Citrus IPA - Batch 1', batch_number: 3 },
}

function installFetch(recipe: any) {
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
        json: async () => (url.includes('/recipes/42') ? recipe : []),
      } as unknown as Response
    })
  )
  return recorded
}

const STUBS: Record<string, any> = [
  'Icon',
  'BeerGlass',
  'RecipeBlock',
  'StyleBlock',
  'FermentablesBlock',
  'MiscsBlock',
  'YeastBlock',
  'MashBlock',
  'WaterBlock',
  'FermentationBlock',
  'EquipmentBlock',
  'NotesBlock',
  'OwnerBadge',
  'OwnerReassign',
].reduce<Record<string, any>>((acc, name) => {
  acc[name] = { name, template: '<div />' }
  return acc
}, {})
// The two that matter here render enough to be read: the link's target, and
// whether the hop block was asked for its stock-link controls.
STUBS.NuxtLink = { name: 'NuxtLink', props: ['to'], template: '<a :href="to"><slot /></a>' }
STUBS.HopsBlock = {
  name: 'HopsBlock',
  props: ['hops', 'showLinkingControls', 'linkedItems'],
  template: '<div data-testid="hops-block" :data-linking="String(!!showLinkingControls)" />',
}

let wrapper: VueWrapper<any> | null = null

async function mountDetail(query: Record<string, string> = {}) {
  vi.stubGlobal('useRoute', () => ({
    path: '/recipes/42',
    params: { id: '42' },
    query,
    fullPath: '/recipes/42',
  }))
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
  // An admin, so the owner control would be there on an ordinary recipe.
  vi.stubGlobal('useCurrentUser', () => ({
    isAdmin: ref(true),
    readOnly: ref(false),
    loaded: ref(true),
    load: vi.fn(),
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

describe('a brewed snapshot on the recipe page', () => {
  it('says which batch it was brewed in and links to it and to its origin', async () => {
    installFetch(SNAPSHOT)
    const page = await mountDetail()

    const banner = page.find('[data-testid="brewed-snapshot-banner"]')
    expect(banner.exists()).toBe(true)
    expect(banner.text()).toContain('This is the recipe as brewed in batch')
    expect(banner.text()).toContain('#3 Citrus IPA - Batch 1')
    const links = banner.findAll('a').map((a) => a.attributes('href'))
    expect(links).toEqual(['/batches/31', '/recipes/9'])
  })

  it('says "as planned" while its batch is in planning (#586)', async () => {
    // Brew day takes the snapshot again from the batch's ingredients, so
    // before it the page is the plan, not the brew.
    installFetch({ ...SNAPSHOT, brewed_batch: { ...SNAPSHOT.brewed_batch, status: 'planning' } })
    const page = await mountDetail()

    const banner = page.find('[data-testid="brewed-snapshot-banner"]')
    expect(banner.text()).toContain('This is the recipe as planned for batch')
    expect(banner.text()).not.toContain('as brewed in batch')
    expect(banner.text()).toContain('#3 Citrus IPA - Batch 1')
    expect(banner.text()).toContain('brew day')
    const links = banner.findAll('a').map((a) => a.attributes('href'))
    expect(links).toEqual(['/batches/31', '/recipes/9'])
  })

  it('says "as brewed" once its batch has left planning', async () => {
    installFetch({ ...SNAPSHOT, brewed_batch: { ...SNAPSHOT.brewed_batch, status: 'fermenting' } })
    const page = await mountDetail()

    const banner = page.find('[data-testid="brewed-snapshot-banner"]')
    expect(banner.text()).toContain('This is the recipe as brewed in batch')
    expect(banner.text()).toContain('It is a record of that brew')
  })

  it('leaves out the origin link when the snapshot has no origin', async () => {
    installFetch({ ...SNAPSHOT, origin_recipe_id: null })
    const page = await mountDetail()

    const links = page
      .find('[data-testid="brewed-snapshot-banner"]')
      .findAll('a')
      .map((a) => a.attributes('href'))
    expect(links).toEqual(['/batches/31'])
  })

  it('cannot be put into edit mode, so no stock-link controls', async () => {
    installFetch(SNAPSHOT)
    const page = await mountDetail()

    await page.vm.toggleMode()
    await flushPromises()

    expect(page.vm.isEditMode).toBe(false)
    expect(page.find('#recipe-name').exists()).toBe(false)
    expect(page.find('[data-testid="hops-block"]').attributes('data-linking')).toBe('false')
  })

  it('opens ?edit=1 read-only and drops the query', async () => {
    installFetch(SNAPSHOT)
    const page = await mountDetail({ edit: '1' })

    expect(page.vm.isEditMode).toBe(false)
    expect(page.find('#recipe-name').exists()).toBe(false)
    expect(routerReplace).toHaveBeenCalledWith({ path: '/recipes/42', query: {} })
  })

  it('offers no image or owner change, and makes no write on load', async () => {
    const recorded = installFetch(SNAPSHOT)
    const page = await mountDetail()

    expect(page.find('[data-testid="recipe-image-action"]').exists()).toBe(false)
    expect(page.findComponent({ name: 'OwnerReassign' }).exists()).toBe(false)
    expect(recorded.every((r) => r.method === 'GET')).toBe(true)
  })
})

describe('an ordinary recipe on the same page', () => {
  it('has no banner and keeps its edit, image and owner controls', async () => {
    installFetch(RECIPE)
    const page = await mountDetail()

    expect(page.find('[data-testid="brewed-snapshot-banner"]').exists()).toBe(false)
    expect(page.find('[data-testid="recipe-image-action"]').exists()).toBe(true)
    expect(page.findComponent({ name: 'OwnerReassign' }).exists()).toBe(true)

    await page.vm.toggleMode()
    await flushPromises()

    expect(page.vm.isEditMode).toBe(true)
    expect(page.find('#recipe-name').exists()).toBe(true)
    expect(page.find('[data-testid="hops-block"]').attributes('data-linking')).toBe('true')
  })
})
