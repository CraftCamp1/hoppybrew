/**
 * Ratings of shared recipes (docs/shared-recipes.md): on the cards, on the
 * recipe, and the dialog that fills in the collection's form on GitHub.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import RateRecipeDialog from '@/components/recipe/shared/RateRecipeDialog.vue'
import SharedRecipeCredit from '@/components/recipe/shared/SharedRecipeCredit.vue'
import { ratingFormUrl, ratingNoteProblem } from '@/lib/sharedRecipe'
import SharedList from '@/pages/library/recipes/index.vue'
import SharedPage from '@/pages/library/recipes/[slug].vue'
import { useSharedRecipes } from '@/composables/useSharedRecipes'
import { DETAIL, LIST, answerWith } from '../utils/sharedRecipes'
import { specGlobals } from '../utils/specGlobals'

specGlobals.definePageMeta = (): void => undefined
specGlobals.useHead = (): void => undefined

const URL_OF = 'https://hoppybrew.github.io/recipes/#backyard-pale-ale'
const STUBS = {
  Icon: { template: '<i />' },
  BeerGlass: { template: '<i />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  FermentablesBlock: true, HopsBlock: true, YeastBlock: true, MiscsBlock: true, NotesBlock: true, FermentationBlock: true,
}

let wrapper: VueWrapper | null = null
const byId = (id: string) => wrapper!.find(`[data-testid="${id}"]`)
/** The dialog is teleported out of the page. */
const inDialog = <T extends HTMLElement>(id: string) => document.body.querySelector<T>(`[data-testid="${id}"]`)

async function open(page: unknown) {
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('useRoute', () => ({ params: { slug: 'backyard-pale-ale' }, query: {} }))
  vi.stubGlobal('useCurrentUser', () => ({ loaded: ref(true), readOnly: ref(false), load: vi.fn() }))
  wrapper = mount(page as typeof SharedList, { global: { stubs: STUBS } })
  await flushPromises()
}

beforeEach(() => specGlobals.clearNuxtState?.())
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

describe('the form on GitHub', () => {
  it('is filled in with the recipe, the score and the note', () => {
    const url = new URL(ratingFormUrl(URL_OF, { name: 'Backyard Pale Ale', score: 4, note: ' Dry & bright \n' })!)
    expect(url.origin + url.pathname).toBe('https://github.com/hoppybrew/recipes/issues/new')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      template: 'rate-recipe.yml', title: 'Rating: Backyard Pale Ale', recipe: 'backyard-pale-ale', score: '4', note: 'Dry & bright',
    })
  })

  it('leaves an empty note out', () => {
    expect(ratingFormUrl(URL_OF, { score: 4, note: '  ' })).not.toContain('note=')
  })

  it.each([
    null, '', 'https://recipes.example.org/#backyard-pale-ale', 'http://hoppybrew.github.io/recipes/#a-b',
    'https://hoppybrew.github.io/recipes/', 'https://hoppybrew.github.io/recipes/#A B',
    'https://hoppybrew.github.io.example.org/recipes/#a-b', 'javascript:alert(1)//.github.io/recipes/#a-b',
  ])('is not offered for %s', (url) => {
    expect(ratingFormUrl(url, { score: 5 })).toBeNull()
  })

  it.each([
    ['', true], ['Went well.\nI used less salt.', true], ['x'.repeat(501), false], ['<b>', false],
    ['see https://a.example', false], ['www.a.example', false], ['[a](b)', false], ['a\n### Score', false],
  ])('a note the collection would refuse is said first: %#', (note, fine) => {
    expect(ratingNoteProblem(note) === null).toBe(fine)
  })
})

describe('the list', () => {
  it('shows the rating, and no "Not brewed yet" for a recipe somebody rated', async () => {
    const list = LIST()
    list.items[1]!.rating = { average: 4.25, count: 3 }
    answerWith(() => list)
    await open(SharedList)
    const rated = byId('shared-recipe-orchard-gate')
    expect(rated.text()).toContain('Rated 4.3 of 5 by 3 brewers')
    expect(rated.find('[data-testid="not-brewed-yet"]').exists()).toBe(false)
    expect(byId('shared-recipe-backyard-pale-ale').find('[data-testid="shared-rating"]').exists()).toBe(false)
  })
})

describe('one recipe', () => {
  it('shows the average, the spread and the notes as plain text', async () => {
    answerWith(() => DETAIL({
      rating: {
        average: 4.5, count: 2, scores: [0, 0, 0, 1, 1],
        notes: [{ by: 'ann', score: 5, date: '2026-12-23', note: '<b>Bright</b>' }],
      },
    }))
    await open(SharedPage)
    const card = byId('shared-recipe-ratings')
    expect(card.text()).toMatch(/4\.5\s*of 5\s*from 2 brewers/)
    expect(card.findAll('[data-testid="rating-spread"] li')).toHaveLength(5)
    expect(byId('rating-note').text()).toContain('<b>Bright</b>')
    expect(byId('rating-note').find('b').exists()).toBe(false)
    expect(byId('not-brewed-yet').exists()).toBe(false)
  })

  it('invites the first rating', async () => {
    answerWith(() => DETAIL())
    await open(SharedPage)
    expect(byId('shared-recipe-ratings').text()).toContain('Nobody has rated this one yet')
    expect(byId('rate-it').exists()).toBe(true)
  })

  it('has no ratings card for a collection without a form', async () => {
    answerWith(() => DETAIL({ url: 'https://recipes.example.org/#backyard-pale-ale' }))
    await open(SharedPage)
    expect(byId('shared-recipe-ratings').exists()).toBe(false)
  })
})

describe('rating it', () => {
  it('opens the form once there is a score, and not with a note it would refuse', async () => {
    wrapper = mount(RateRecipeDialog, {
      props: { open: true, url: URL_OF, name: 'Backyard Pale Ale' }, global: { stubs: STUBS }, attachTo: document.body,
    })
    await flushPromises()
    expect(inDialog('rate-open-form')).toBeNull()
    expect(inDialog<HTMLButtonElement>('rate-open-form-off')!.disabled).toBe(true)

    inDialog<HTMLInputElement>('rate-4')!.click()
    await flushPromises()
    expect(inDialog('rate-label')!.textContent).toBe('Very good')
    const link = inDialog<HTMLAnchorElement>('rate-open-form')!
    expect(new URL(link.href).searchParams.get('score')).toBe('4')
    expect(link.rel).toContain('noopener')

    const note = inDialog<HTMLTextAreaElement>('rate-note')!
    note.value = 'see https://a.example'
    note.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(inDialog('rate-open-form')).toBeNull()
    expect(document.body.textContent).toContain('Leave the links out.')
  })

  it('is offered on a copy among your own recipes, not twice on the shared recipe', () => {
    const source = { url: URL_OF, name: 'Backyard Pale Ale', author: 'Sam' }
    wrapper = mount(SharedRecipeCredit, { props: { source, copy: true }, global: { stubs: STUBS } })
    expect(byId('rate-it').exists()).toBe(true)
    wrapper.unmount()
    wrapper = mount(SharedRecipeCredit, { props: { source }, global: { stubs: STUBS } })
    expect(byId('rate-it').exists()).toBe(false)
  })
})

describe('Trending', () => {
  function useList() {
    let list!: ReturnType<typeof useSharedRecipes>
    wrapper = mount({ setup: () => { list = useSharedRecipes(); return () => null } })
    return list
  }
  const labels = (list: ReturnType<typeof useSharedRecipes>) => list.sorts.value.map((sort) => sort.label)

  it('is a choice only once enough recipes were rated lately', async () => {
    let answer = LIST()
    answerWith(() => answer)
    const list = useList()
    await list.load()
    expect(labels(list)).not.toContain('Trending')
    expect(labels(list)).toContain('Best rated')
    answer = LIST({ trending: true })
    await list.load()
    expect(labels(list)).toContain('Trending')
  })

  it('goes back to the newest when there is no trend any more', async () => {
    let answer = LIST({ trending: true })
    answerWith(() => answer)
    const list = useList()
    list.filters.value.sort = 'trending'
    await list.load()
    expect(list.filters.value.sort).toBe('trending')
    answer = LIST({ trending: false })
    await list.load()
    expect(list.filters.value.sort).toBe('newest')
  })
})
