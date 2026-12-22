/**
 * Shared Recipes (docs/shared-recipes.md): the list in each of its states, one
 * recipe, and copying it. The pages and composables are the real ones over a
 * stand-in server.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { ALL, sharedRecipesQuery, useSharedRecipes } from '@/composables/useSharedRecipes'
import { useToast } from '@/composables/useToast'
import SharedList from '@/pages/library/recipes/index.vue'
import SharedPage from '@/pages/library/recipes/[slug].vue'
import { DETAIL, LIST, answerWith } from '../utils/sharedRecipes'
import { specGlobals } from '../utils/specGlobals'

specGlobals.definePageMeta = (): void => undefined
specGlobals.useHead = (): void => undefined

const push = vi.fn()
const STUBS = {
  Icon: { template: '<i />' },
  BeerGlass: { template: '<i data-testid="glass" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  FermentablesBlock: { props: ['fermentables'], template: '<div data-testid="fermentables">{{ fermentables.length }}</div>' },
  HopsBlock: true, YeastBlock: true, MiscsBlock: true, NotesBlock: true, FermentationBlock: true,
}

let wrapper: VueWrapper | null = null
const byId = (id: string) => wrapper!.find(`[data-testid="${id}"]`)

async function open(page: unknown, role: 'writer' | 'viewer' = 'writer') {
  vi.stubGlobal('useRouter', () => ({ push }))
  vi.stubGlobal('useRoute', () => ({ params: { slug: 'backyard-pale-ale' }, query: {} }))
  vi.stubGlobal('useCurrentUser', () => ({
    loaded: ref(true), readOnly: ref(role === 'viewer'), load: vi.fn(),
  }))
  wrapper = mount(page as typeof SharedList, { global: { stubs: STUBS } })
  await flushPromises()
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  push.mockReset()
  useToast().clear()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the list', () => {
  it('shows a card for each recipe, and which have not been brewed', async () => {
    answerWith(() => LIST())
    await open(SharedList)
    expect(byId('list-page-count').text()).toBe('2 recipes')
    const beer = byId('shared-recipe-backyard-pale-ale')
    expect(beer.attributes('href')).toBe('/library/recipes/backyard-pale-ale')
    expect(beer.text()).toMatch(/ABV\s*5\.0%.*OG\s*1\.049.*IBU\s*30.*EBC\s*11/)
    expect(beer.text()).not.toContain('Not brewed yet')
    const cider = byId('shared-recipe-orchard-gate')
    expect(cider.text()).toContain('Not brewed yet')
    expect(cider.text()).toMatch(/FG\s*1\.000/)
    expect(cider.text()).not.toMatch(/IBU|EBC/)
    expect(cider.find('[data-testid="glass"]').exists()).toBe(false)
  })

  it('has no beverage filter while the collection holds one kind', async () => {
    answerWith(() => LIST({ beverage_types: ['beer'] }))
    await open(SharedList)
    expect(byId('beverage-type-filter').exists()).toBe(false)
    expect(byId('style-filter').exists()).toBe(true)
  })

  it('shows the last copy with its date when the collection does not answer', async () => {
    answerWith(() => LIST({ status: 'cached', message: 'This is the last copy.' }))
    await open(SharedList)
    expect(byId('shared-recipes-cached').text()).toContain('20 Dec 2026')
    expect(byId('shared-recipes').exists()).toBe(true)
  })

  const nothing = { total: 0, items: [], styles: [], beverage_types: [] }
  it('says when there is nothing to show, with a way to ask again', async () => {
    let answer = LIST({ ...nothing, status: 'unavailable', message: 'Cannot be reached.' })
    const sent = answerWith(() => answer)
    await open(SharedList)
    expect(byId('list-error').text()).toContain('Cannot be reached.')
    expect(byId('list-toolbar').exists()).toBe(false)
    answer = LIST()
    await byId('shared-recipes-retry').trigger('click')
    await flushPromises()
    expect(sent).toHaveLength(2)
    expect(byId('shared-recipes').exists()).toBe(true)
  })

  it('tells switched off from empty', async () => {
    answerWith(() => LIST({ ...nothing, status: 'off' }))
    await open(SharedList)
    expect(byId('list-empty').text()).toContain('HOPPYBREW_SHARED_RECIPES_URL')
    wrapper!.unmount()
    answerWith(() => LIST(nothing))
    await open(SharedList)
    expect(byId('list-empty').text()).toContain('No shared recipes yet')
  })

  it('shows a refusal of HoppyBrew itself', async () => {
    answerWith(() => [500, { detail: 'Broken' }])
    await open(SharedList)
    expect(byId('list-error').text()).toContain('Broken')
  })
})

describe('search and filters', () => {
  it('asks the server, which searches', () => {
    expect(sharedRecipesQuery({ search: ' pale & dry ', beverageType: 'beer', style: 'Dry Stout', sort: 'name' }))
      .toBe('sort=name&search=pale+%26+dry&beverage_type=beer&style=Dry+Stout')
    expect(sharedRecipesQuery({ search: ' ', beverageType: ALL, style: ALL, sort: 'newest' })).toBe('sort=newest')
  })

  it('waits for the typing to pause, and forgets the style when the beverage changes', async () => {
    vi.useFakeTimers()
    const sent = answerWith(() => LIST())
    let list!: ReturnType<typeof useSharedRecipes>
    wrapper = mount({ setup: () => { list = useSharedRecipes(); return () => null } })
    list.filters.value.search = 'c'
    await vi.advanceTimersByTimeAsync(100)
    list.filters.value.search = 'ci'
    await vi.advanceTimersByTimeAsync(299)
    expect(sent).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(sent.map((s) => s.path)).toEqual(['/shared-recipes?sort=newest&search=ci'])
    list.filters.value.style = 'Dry Stout'
    await vi.advanceTimersByTimeAsync(1)
    list.filters.value.beverageType = 'cider'
    await vi.advanceTimersByTimeAsync(1)
    expect(sent.at(-1)!.path).toBe('/shared-recipes?sort=newest&search=ci&beverage_type=cider')
    list.clearFilters()
    await vi.advanceTimersByTimeAsync(300)
    expect(sent.at(-1)!.path).toBe('/shared-recipes?sort=newest')
  })

  it('does not let a slow old answer replace a newer one', async () => {
    const waiting: Array<(value: unknown) => void> = []
    answerWith(() => new Promise((resolve) => waiting.push(resolve)))
    let list!: ReturnType<typeof useSharedRecipes>
    wrapper = mount({ setup: () => { list = useSharedRecipes(); return () => null } })
    const first = list.load()
    const second = list.load()
    waiting[1](LIST({ total: 9 }))
    await second
    waiting[0](LIST({ total: 1 }))
    await first
    expect(list.total.value).toBe(9)
    expect(list.loading.value).toBe(false)
  })
})

describe('one recipe', () => {
  it('shows the credit, the licence and the ingredients', async () => {
    answerWith(() => DETAIL())
    await open(SharedPage)
    expect(byId('shared-recipe-author').text()).toBe('Sam')
    expect(byId('shared-recipe-licence').find('a').attributes('href')).toContain('creativecommons.org')
    expect(byId('shared-recipe-link').attributes()).toMatchObject({
      href: 'https://hoppybrew.github.io/recipes/#backyard-pale-ale', rel: 'noopener noreferrer',
    })
    expect(byId('not-brewed-yet').exists()).toBe(true)
    expect(byId('fermentables').text()).toBe('1')
    expect(byId('vital-og').text()).toContain('1.049')
    expect(wrapper!.text()).toMatch(/66°C.*60 min/s)
    expect(wrapper!.text()).toContain('100 ppm')
  })

  it('copies it and opens the copy', async () => {
    const sent = answerWith((s) => (s.method === 'POST' ? [201, { id: 77, name: 'Backyard Pale Ale' }] : DETAIL()))
    await open(SharedPage)
    await byId('copy-shared-recipe').trigger('click')
    await flushPromises()
    expect(sent.at(-1)).toMatchObject({ method: 'POST', path: '/shared-recipes/backyard-pale-ale/copy' })
    expect(push).toHaveBeenCalledWith('/recipes/77')
  })

  it('stays and says why when the copy is refused', async () => {
    answerWith((s) => (s.method === 'POST' ? [503, { detail: 'Not now.' }] : DETAIL()))
    await open(SharedPage)
    await byId('copy-shared-recipe').trigger('click')
    await flushPromises()
    expect(push).not.toHaveBeenCalled()
    expect(useToast().toasts.value.map((t) => t.message)).toEqual(['Not now.'])
    expect(byId('copy-shared-recipe').attributes('disabled')).toBeUndefined()
  })

  it('offers a viewer no copy', async () => {
    answerWith(() => DETAIL())
    await open(SharedPage, 'viewer')
    expect(byId('copy-shared-recipe').exists()).toBe(false)
    expect(byId('copy-not-allowed').exists()).toBe(true)
  })

  it('shows the server\'s reason when it cannot be read', async () => {
    answerWith(() => [502, { detail: 'This recipe cannot be read right now.' }])
    await open(SharedPage)
    expect(byId('shared-recipe-error').text()).toContain('cannot be read right now')
    expect(byId('copy-shared-recipe').exists()).toBe(false)
  })
})
