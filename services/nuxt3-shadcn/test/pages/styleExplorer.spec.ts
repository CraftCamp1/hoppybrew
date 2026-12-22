/**
 * The two ways to explore the Styles page: the chart and "Find by taste". The
 * page, its composables and its components are the real ones over a stand-in
 * server.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { clearCurrentUser } from '@/composables/useCurrentUser'
import { useSharedRecipes } from '@/composables/useSharedRecipes'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { useViewMode } from '@/composables/useViewMode'
import BeerStylesPage from '@/pages/beer-styles/index.vue'
import SharedRecipesPage from '@/pages/library/recipes/index.vue'
import { LIST, answerWith, type Sent } from '../utils/sharedRecipes'
import { specGlobals } from '../utils/specGlobals'

const SOURCES = [{ id: 8, name: 'Brewers Association 2026', abbreviation: 'BA' }, { id: 2, name: 'BJCP 2021' }, { id: 9, name: 'BJCP Cider 2025' }]
const numbers = { abv_min: 4.4, abv_max: 5.4, ibu_min: 30, ibu_max: 50, color_min_srm: 4, color_max_srm: 7, beverage_type: 'beer' }
const STYLES = [
  { ...numbers, id: 1, guideline_source_id: 8, name: 'American-Style Pale Ale' },
  { ...numbers, id: 2, guideline_source_id: 2, name: 'American Pale Ale' },
  { ...numbers, id: 3, guideline_source_id: 8, name: 'Strong Porter', ibu_min: 72, ibu_max: 1 },
  { id: 4, guideline_source_id: 8, name: 'Coffee Beer', beverage_type: 'beer' },
  { id: 5, guideline_source_id: 9, name: 'Common Cider', beverage_type: 'cider', abv_min: 4.5, abv_max: 8 },
]
const RECIPES = [{ id: 11, name: 'House Pale', beverage_type: 'beer', abv: 5.1, ibu: 41, style_id: 2, style: { id: 2, name: 'American Pale Ale' } }]

const STUBS = {
  Icon: { template: '<i />' },
  BeerGlass: { template: '<i />' },
  NuxtLink: {
    props: ['to'],
    computed: { href() { const to = (this as any).to; return typeof to === 'string' ? to : `${to.path}?${new URLSearchParams(to.query)}` } },
    template: '<a :href="href" @click.prevent><slot /></a>',
  },
}
const push = vi.fn()
const replace = vi.fn()
const route = reactive<{ path: string; params: object; query: Record<string, string> }>({ path: '/beer-styles', params: {}, query: {} })
const viewMode = () => useViewMode<string>('beer-styles', 'grid')

let wrapper: VueWrapper | null = null
const all = (id: string) => wrapper!.findAll(`[data-testid="${id}"]`)
const one = (id: string) => wrapper!.find(`[data-testid="${id}"]`)

function serve(shared: (sent: Sent) => unknown = () => LIST(), styles: unknown[] = STYLES) {
  return answerWith((sent) => {
    if (sent.path.includes('/auth/me')) return { id: 1, username: 'sam', role: 'admin', is_active: true }
    if (sent.path.startsWith('/shared-recipes')) return shared(sent)
    if (sent.path.startsWith('/recipes')) return RECIPES
    if (sent.path.startsWith('/beer-styles')) return styles
    if (sent.path.includes('source')) return SOURCES
    return null
  })
}

async function open(page: unknown = BeerStylesPage) {
  wrapper = mount(page as typeof BeerStylesPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } }, attachTo: document.body })
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  clearCurrentUser()
  specGlobals.clearNuxtState?.()
  localStorage.clear()
  push.mockReset()
  replace.mockReset()
  route.path = '/beer-styles'
  route.query = {}
  viewMode().value = 'chart'
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useHead', () => {})
  vi.stubGlobal('useUserPreferences', useUserPreferences)
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useRoute', () => route)
  vi.stubGlobal('useRouter', () => ({ push, replace }))
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  viewMode().value = 'grid'
  vi.unstubAllGlobals()
})

describe('the style chart', () => {
  it('draws one guideline for each drink and says which', async () => {
    serve()
    await open()
    expect(one('style-chart-source').text()).toContain('Brewers Association 2026 and BJCP Cider 2025')
    expect(all('style-chart-row').map((row) => row.find('a').text())).toEqual(['American-Style Pale Ale', 'Strong Porter', 'Common Cider'])
    expect(one('styles-without-numbers').text()).toContain('Coffee Beer')
  })

  it('draws no bar for an upside-down range, and no bitterness for a cider', async () => {
    serve()
    await open()
    const [, porter, cider] = all('style-chart-row')
    expect(porter!.find('[data-testid="style-bar-abv"]').exists()).toBe(true)
    expect(porter!.find('[data-testid="style-bar-ibu"]').exists()).toBe(false)
    expect(porter!.text()).toContain('Bitterness: no range given')
    expect(cider!.text()).not.toContain('Bitterness')
    expect(one('no-ibu').text()).toBe('Cider has no IBU')
  })

  it('marks the brewer’s own and the shared recipes, each a link to the recipe', async () => {
    serve()
    await open()
    const row = all('style-chart-row')[0]!
    expect(row.findAll('[data-testid="own-recipe-mark"]').map((mark) => mark.attributes('href'))).toEqual(['/recipes/11', '/recipes/11'])
    expect(row.find('[data-testid="shared-recipe-mark"]').attributes('href')).toBe('/library/recipes/backyard-pale-ale')
  })

  it('opens the style from the row, and the details from the arrow', async () => {
    serve()
    await open()
    const row = all('style-chart-row')[0]!
    await row.find('[data-testid="style-chart-details-toggle"]').trigger('click')
    expect(push).not.toHaveBeenCalled()
    const details = row.find('[data-testid="style-chart-details"]').text()
    expect(details).toMatch(/Alcohol\s*4\.4–5\.4 %/)
    expect(details).toContain('House Pale (5.1 %, 41 IBU)')
    expect(details).toContain('Backyard Pale Ale (5 %, 30 IBU)')
    await row.find('[data-testid="style-bar-abv"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/beer-styles/1')
  })

  it.each([
    ['cannot be reached', () => [502, { detail: 'no' }], true],
    ['has no answer from the collection', () => LIST({ status: 'unavailable', items: [] }), true],
    ['has them switched off', () => LIST({ status: 'off', items: [] }), false],
  ])('is there without shared recipes when the server %s', async (_, answer, says) => {
    serve(answer)
    await open()
    expect(all('style-chart-row')).toHaveLength(3)
    expect(all('own-recipe-mark')).toHaveLength(2)
    expect(all('shared-recipe-mark')).toHaveLength(0)
    expect(one('shared-recipes-missing').exists()).toBe(says)
  })

  it('does not wait for the recipes', async () => {
    serve(() => new Promise(() => {}))
    await open()
    expect(all('style-chart-row')).toHaveLength(3)
  })
})

describe('asking for the recipes', () => {
  const asked = (log: Sent[]) => log.filter((sent) => /^\/(shared-)?recipes/.test(sent.path)).length

  it('happens when the chart or the tastes are opened, once, and not for the cards', async () => {
    viewMode().value = 'grid'
    const log = serve()
    await open()
    expect(asked(log)).toBe(0)
    viewMode().value = 'chart'
    await flushPromises()
    expect(asked(log)).toBe(2)
    route.query = { view: 'taste' }
    await flushPromises()
    expect(asked(log)).toBe(2)
  })

  it('does not happen on an install without styles, which keeps its empty state', async () => {
    const log = serve(undefined, [])
    await open()
    expect(asked(log)).toBe(0)
    expect(one('list-empty').exists()).toBe(true)
    expect(one('styles-tabs').exists()).toBe(false)
  })
})

describe('find by taste', () => {
  it('goes from a taste to a kind to the styles, one address each', async () => {
    serve()
    route.query = { view: 'taste' }
    await open()
    expect(one('list-toolbar').exists()).toBe(false)
    // Only tastes that lead somewhere with these five styles.
    expect(wrapper!.findAll('[aria-labelledby="taste-question"] a').map((link) => link.text())).toEqual(['Hoppy', 'Roasty', 'Apple and pear'])
    expect(one('taste-hoppy').attributes('href')).toBe('/beer-styles?view=taste&taste=hoppy')

    route.query = { view: 'taste', taste: 'hoppy' }
    await flushPromises()
    expect(one('taste-hoppy').attributes('aria-current')).toBe('true')
    expect(one('kind-dry').attributes('href')).toBe('/beer-styles?view=taste&taste=hoppy&kind=dry')
    expect(one('kind-dry').text()).toContain('1 style')
    expect(one('taste-results').exists()).toBe(false)

    route.query = { view: 'taste', taste: 'hoppy', kind: 'dry' }
    await flushPromises()
    // In two guidelines, shown once.
    expect(all('taste-style')).toHaveLength(1)
    const found = one('taste-style')
    expect(found.find('a').attributes('href')).toBe('/beer-styles/1')
    expect(found.find('[data-testid="own-recipes"]').text()).toMatch(/1 recipe of yours:\s*House Pale/)
    const shared = found.find('[data-testid="shared-recipes-link"] a')
    expect(shared.text()).toBe('1 shared recipe')
    expect(shared.attributes('href')).toBe('/library/recipes?style=American-Style+Pale+Ale')
  })

  it('has ciders, and starts over on a word it does not know', async () => {
    serve()
    route.query = { view: 'taste', taste: 'apple', kind: 'fresh' }
    await open()
    expect(one('taste-style').text()).toContain('4.5–8 % alcohol')
    expect(one('taste-style').text()).not.toContain('IBU')
    route.query = { view: 'taste', taste: 'soapy', kind: 'fresh' }
    await flushPromises()
    expect(one('taste-results').exists()).toBe(false)
    expect(one('taste-hoppy').exists()).toBe(true)
  })
})

describe('Shared Recipes opened on a style', () => {
  it('asks for that style only, and drops it from the address once the filter changes', async () => {
    const log = serve()
    route.path = '/library/recipes'
    route.query = { style: 'Common Cider' }
    await open(SharedRecipesPage)
    expect(log.filter((sent) => sent.path.startsWith('/shared-recipes')).at(-1)!.path).toContain('style=Common+Cider')
    expect(replace).not.toHaveBeenCalled()
    useSharedRecipes().clearFilters()
    await flushPromises()
    expect(replace).toHaveBeenCalledWith({ path: '/library/recipes', query: {} })
  })
})
