/**
 * Creating a cider recipe, and starting a batch from one
 * (docs/beverage-types.md).
 *
 * The new-recipe form asks what is being made first. Beer is preselected and
 * a beer is posted exactly as before; a cider has no brewing method, no boil
 * and no efficiency, and is posted with `beverage_type: 'cider'`. A cider
 * recipe is brewed like a beer one: the recipe list starts a batch from it,
 * and the new-batch form offers it, with a filter by drink once the recipes
 * hold more than one.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBatches } from '@/composables/useBatches'
import { useRecipes } from '@/composables/useRecipes'
import { useViewMode } from '@/composables/useViewMode'
import NewBatch from '@/pages/batches/newBatch.vue'
import RecipesPage from '@/pages/recipes/index.vue'
import NewRecipe from '@/pages/recipes/newRecipe.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useBatches = useBatches
specGlobals.useRecipes = useRecipes
specGlobals.useViewMode = useViewMode
specGlobals.useHead = (): void => undefined
specGlobals.definePageMeta = (): void => undefined

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
// The query the new-batch form is opened with (a recipe's "Brew this").
const routeQuery = vi.hoisted(() => ({ value: {} as Record<string, string> }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/', params: {}, query: routeQuery.value }),
}))
vi.mock('@/components/batch/InventoryAvailabilityCheck.vue', () => ({
  default: { name: 'InventoryAvailabilityCheck', template: '<div />' },
}))

interface Sent {
  url: string
  method: string
  body: any
}

let sent: Sent[]
let recipes: Array<Record<string, unknown>>
let wrapper: VueWrapper | null = null

beforeEach(() => {
  sent = []
  recipes = []
  routeQuery.value = {}
  localStorage.clear()
  specGlobals.clearNuxtState?.()
  useViewMode('recipes-beverage-type', 'all').value = 'all'
  useViewMode('recipes', 'table').value = 'table'
  useViewMode('new-batch-beverage-type', 'all').value = 'all'
  for (const fn of Object.values(router)) fn.mockClear()
  vi.stubGlobal('useRouter', () => router)
  vi.stubGlobal('useRoute', () => ({ path: '/', params: {}, query: {}, fullPath: '/' }))
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    buildUrl: (p: string) => `/api${p.startsWith('/') ? p : '/' + p}`,
  }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      sent.push({ url, method, body: init.body ? JSON.parse(String(init.body)) : undefined })
      let body: unknown = []
      if (method === 'POST') body = { id: 77 }
      else if (/\/recipes(\?|$)/.test(url)) body = recipes
      return {
        ok: true,
        status: method === 'POST' ? 201 : 200,
        statusText: 'OK',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => body,
        text: async () => JSON.stringify(body),
      } as unknown as Response
    })
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

// --------------------------------------------------------------------------
// The new-recipe form
// --------------------------------------------------------------------------

const formStubs = {
  Loading: { props: ['title'], template: '<div />' },
  Button: { props: ['disabled', 'variant', 'size'], template: '<button :disabled="disabled"><slot /></button>' },
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
}

async function openForm() {
  wrapper = mount(NewRecipe, { global: { stubs: formStubs } })
  await flushPromises()
  return wrapper
}

async function save(form: VueWrapper) {
  await form.findAll('button').find((b) => /Save Recipe/.test(b.text()))!.trigger('click')
  await flushPromises()
}

const posted = () => sent.find((s) => s.method === 'POST')
const styleRequests = () => sent.filter((s) => s.url.includes('/beer-styles')).map((s) => s.url)
const choice = (form: VueWrapper, key: string) => form.get(`[data-testid="beverage-type-${key}"]`)

describe('the new-recipe form', () => {
  it('asks what is being made before anything else, with beer chosen', async () => {
    const form = await openForm()
    const asked = form.get('[data-testid="beverage-type-choice"]')
    expect(asked.text()).toContain('What are you making?')
    expect(asked.findAll('[role="radio"]').map((b) => b.text())).toEqual(['Beer', 'Cider'])
    expect(choice(form, 'beer').attributes('aria-checked')).toBe('true')
    expect(choice(form, 'cider').attributes('aria-checked')).toBe('false')
    // It comes before the name box.
    const html = form.html()
    expect(html.indexOf('beverage-type-choice')).toBeLessThan(html.indexOf('id="name"'))
    // A beer form is the form it was.
    for (const id of ['select#type', 'input#boil_size', 'input#boil_time', 'input#efficiency']) {
      expect(form.find(id).exists(), id).toBe(true)
    }
    expect(styleRequests()).toEqual(['/api/beer-styles?beverage_type=beer&limit=1000'])
  })

  it('posts a beer without a beverage type, as before', async () => {
    const form = await openForm()
    await form.find('input#name').setValue('House Pale')
    await form.find('input#batch_size').setValue('20')
    await form.find('input#boil_time').setValue('60')
    await save(form)
    expect(posted()?.body).toEqual({ name: 'House Pale', type: 'All Grain', batch_size: 20, boil_time: 60, version: 1 })
  })

  it('still needs a boil time for a beer', async () => {
    const form = await openForm()
    await form.find('input#name').setValue('House Pale')
    await form.find('input#batch_size').setValue('20')
    await save(form)
    expect(posted()).toBeUndefined()
    expect(form.get('[role="alert"]').text()).toContain('Required fields are missing')
  })

  it('has no method, boil or efficiency for a cider, and offers cider styles', async () => {
    const form = await openForm()
    await choice(form, 'cider').trigger('click')
    await flushPromises()

    expect(choice(form, 'cider').attributes('aria-checked')).toBe('true')
    for (const id of ['select#type', 'input#boil_size', 'input#boil_time', 'input#efficiency']) {
      expect(form.find(id).exists(), id).toBe(false)
    }
    for (const id of ['input#name', 'input#batch_size', 'input#og', 'input#fg', 'select#style_id']) {
      expect(form.find(id).exists(), id).toBe(true)
    }
    expect(styleRequests()).toEqual([
      '/api/beer-styles?beverage_type=beer&limit=1000',
      '/api/beer-styles?beverage_type=cider&limit=1000',
    ])
    expect(form.get('[data-testid="new-recipe-ingredients-note"]').text()).toContain('juice, sugars, additives and yeast')
  })

  it('posts a cider with its type and only the boxes a cider has', async () => {
    const form = await openForm()
    // Typed while the form was still a beer form: not sent for a cider.
    await form.find('input#boil_time').setValue('60')
    await form.find('input#efficiency').setValue('72')
    await choice(form, 'cider').trigger('click')
    await flushPromises()
    await form.find('input#name').setValue('Dry House Cider')
    await form.find('input#batch_size').setValue('20')
    await save(form)

    expect(posted()?.url).toBe('/api/recipes')
    expect(posted()?.body).toEqual({ name: 'Dry House Cider', batch_size: 20, beverage_type: 'cider', version: 1 })
    expect(router.replace).toHaveBeenCalledWith('/recipes/77')
  })
})

// --------------------------------------------------------------------------
// The recipe list
// --------------------------------------------------------------------------

const slot = { template: '<div><slot /></div>' }
const listStubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  OwnerBadge: true,
  BeerGlass: true,
  Select: true,
  DropdownMenu: slot,
  DropdownMenuTrigger: slot,
  DropdownMenuContent: slot,
  DropdownMenuLabel: slot,
  DropdownMenuSeparator: true,
  DropdownMenuItem: {
    inheritAttrs: false,
    props: ['disabled'],
    template: '<button class="menu-item" :disabled="disabled" v-bind="$attrs"><slot /></button>',
  },
}
const listComponents = { Badge, Button, Table, TableBody, TableCell, TableHead, TableHeader, TableRow }

async function openList() {
  wrapper = mount(RecipesPage, { global: { components: listComponents, stubs: listStubs } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

// `startBatch` posts through Nuxt's `$fetch`.
const startBatchRequest = vi.fn(async (_url: string, _options: { method: string; body: string }) => ({ id: 5 }))
const batchPosts = () =>
  startBatchRequest.mock.calls.map(([url, options]) => ({ url, body: JSON.parse(options.body) }))

describe('the recipe list', () => {
  beforeEach(() => {
    startBatchRequest.mockClear()
    vi.stubGlobal('$fetch', startBatchRequest)
    recipes = [
      { id: 1, name: 'House Pale', type: 'All Grain', batch_size: 20, beverage_type: 'beer' },
      { id: 2, name: 'Dry House Cider', type: null, batch_size: 20, beverage_type: 'cider' },
    ]
  })

  it('starts a batch from a cider row like from a beer row', async () => {
    const list = await openList()
    // Nothing is blocked, and nothing says "later".
    expect(list.find('[data-testid="start-batch-blocked-1"]').exists()).toBe(false)
    expect(list.find('[data-testid="start-batch-blocked-2"]').exists()).toBe(false)
    expect(list.text()).not.toContain('next release')

    const start = list.findAll('.menu-item').filter((item) => item.text() === 'Start Batch')
    expect(start).toHaveLength(2)
    const ciderRow = list.findAll('tr').find((tr) => tr.text().includes('Dry House Cider'))!
    await ciderRow.findAll('.menu-item').find((item) => item.text() === 'Start Batch')!.trigger('click')
    await flushPromises()
    expect(batchPosts()).toHaveLength(1)
    // The recipe is all the request names: the batch takes its type from it.
    expect(batchPosts()[0].body).toMatchObject({ recipe_id: 2 })
    expect(batchPosts()[0].body).not.toHaveProperty('beverage_type')
  })

  it('brews from a cider card', async () => {
    useViewMode<'table' | 'cards'>('recipes', 'table').value = 'cards'
    const list = await openList()
    for (const id of ['brew-1', 'brew-2']) {
      const brew = list.get(`[data-testid="${id}"]`)
      expect(brew.attributes('disabled')).toBeUndefined()
      expect(brew.attributes('title')).toBeUndefined()
    }

    await list.get('[data-testid="brew-2"]').trigger('click')
    await flushPromises()
    expect(batchPosts()).toHaveLength(1)
    expect(batchPosts()[0].body).toMatchObject({ recipe_id: 2 })
  })

  it('shows no empty method badge for a recipe without a method', async () => {
    const list = await openList()
    const row = list.findAll('tr').find((tr) => tr.text().includes('Dry House Cider'))!
    expect(row.find('[data-testid="beverage-type-badge-cider"]').exists()).toBe(true)
    expect(row.text()).not.toContain('All Grain')
    // The type cell holds the beverage badge and nothing beside it.
    const cell = row.get('[data-testid="beverage-type-badge-cider"]').element.parentElement!
    expect(cell.children).toHaveLength(1)
    const beer = list.findAll('tr').find((tr) => tr.text().includes('House Pale'))!
    expect(beer.text()).toContain('All Grain')
  })
})

// --------------------------------------------------------------------------
// The new-batch form
// --------------------------------------------------------------------------

const pickerStubs = {
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}

async function openNewBatch() {
  wrapper = mount(NewBatch, { global: { stubs: pickerStubs } })
  await flushPromises()
  await flushPromises()
  return wrapper
}

describe('the new-batch form', () => {
  const MIXED = [
    { id: 1, name: 'House Pale', batch_size: 20, beverage_type: 'beer' },
    { id: 2, name: 'Dry House Cider', batch_size: 20, beverage_type: 'cider' },
    { id: 3, name: 'Old Stout', batch_size: 20 },
  ]
  const options = (form: VueWrapper) => form.findAll('.option').map((o) => o.text())
  const choice = (form: VueWrapper, value: string) =>
    form.get(`[data-testid="new-batch-beverage-${value}"]`)

  it('offers every recipe, cider included, and nothing says "later"', async () => {
    recipes = MIXED
    const form = await openNewBatch()
    expect(options(form)).toEqual(['House Pale', 'Dry House Cider', 'Old Stout'])
    expect(form.find('[data-testid="not-brewable-note"]').exists()).toBe(false)
    expect(form.text()).not.toContain('next release')
  })

  it('narrows the picker to one drink', async () => {
    recipes = MIXED
    const form = await openNewBatch()
    const filter = form.get('[data-testid="new-batch-beverage-filter"]')
    expect(filter.findAll('button').map((b) => b.text())).toEqual(['All', 'Beer', 'Cider'])
    expect(choice(form, 'all').attributes('aria-pressed')).toBe('true')

    await choice(form, 'cider').trigger('click')
    expect(options(form)).toEqual(['Dry House Cider'])
    expect(choice(form, 'cider').attributes('aria-pressed')).toBe('true')

    // A recipe from before the column is a beer.
    await choice(form, 'beer').trigger('click')
    expect(options(form)).toEqual(['House Pale', 'Old Stout'])

    await choice(form, 'all').trigger('click')
    expect(options(form)).toHaveLength(3)
  })

  it('remembers the drink, and follows the recipe it was opened for', async () => {
    recipes = MIXED
    useViewMode<'all' | 'beer' | 'cider'>('new-batch-beverage-type', 'all').value = 'beer'
    routeQuery.value = { prefill: JSON.stringify({ recipe_id: 2, recipe_name: 'Dry House Cider' }) }
    const form = await openNewBatch()
    // Opened from the cider's "Brew this": the picker shows ciders, not the
    // remembered beers, so the chosen recipe is one it offers.
    expect(choice(form, 'cider').attributes('aria-pressed')).toBe('true')
    expect(options(form)).toEqual(['Dry House Cider'])
    expect(form.get('[data-testid="new-batch-beverage-note"]').text()).toContain(
      'The batch takes its type from the recipe.'
    )
    expect(
      form.find('[data-testid="new-batch-beverage-note"] [data-testid="beverage-type-badge-cider"]').exists()
    ).toBe(true)
  })

  it('posts the recipe and no type: the batch takes it from the recipe', async () => {
    recipes = MIXED
    routeQuery.value = { prefill: JSON.stringify({ recipe_id: 2, recipe_name: 'Dry House Cider' }) }
    const form = await openNewBatch()
    await form.get('form').trigger('submit')
    await flushPromises()
    const posts = sent.filter((r) => r.method === 'POST' && /\/batches$/.test(r.url))
    expect(posts).toHaveLength(1)
    expect(posts[0].body).toMatchObject({ recipe_id: 2 })
    expect(posts[0].body).not.toHaveProperty('beverage_type')
  })

  it('shows no filter with only beer in the library', async () => {
    recipes = [{ id: 1, name: 'House Pale', batch_size: 20 }]
    const form = await openNewBatch()
    expect(options(form)).toEqual(['House Pale'])
    expect(form.find('[data-testid="not-brewable-note"]').exists()).toBe(false)
    expect(form.find('[data-testid="new-batch-beverage-filter"]').exists()).toBe(false)
    expect(form.find('[data-testid="new-batch-beverage-note"]').exists()).toBe(false)
  })
})
