/**
 * Adding, editing and removing a recipe's ingredients on the recipe page.
 *
 * Found in a fresh-install test: a recipe created in the app could not get a
 * single ingredient. The new-recipe form showed four ingredient boxes that
 * took no input, the recipe page's Edit had no ingredient section, and
 * nothing in the app called `POST/PUT/DELETE /recipes/{id}/ingredients/...`.
 *
 * The real page, the real ingredient blocks and the real dialogs run here
 * over a small in-memory API (`server` below), so what is asserted is the
 * request that would go out and what the page shows from the answer. The
 * radix dialogs portal into `document.body`, so they are looked for there.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import FermentablesBlock from '@/components/recipe/FermentablesBlock.vue'
import HopsBlock from '@/components/recipe/HopsBlock.vue'
import MiscsBlock from '@/components/recipe/MiscsBlock.vue'
import RecipeIngredientRowActions from '@/components/recipe/RecipeIngredientRowActions.vue'
import YeastBlock from '@/components/recipe/YeastBlock.vue'
import { useRecipes } from '@/composables/useRecipes'
import { useToast } from '@/composables/useToast'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { EBC_PER_SRM } from '@/lib/colour'
import NewRecipe from '@/pages/recipes/newRecipe.vue'
import RecipeDetail from '@/pages/recipes/[id]/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useRecipes = useRecipes
specGlobals.useHead = (): void => undefined

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/recipes/42', params: { id: '42' }, query: {} }),
}))
vi.mock('@/components/recipe/StyleMatchCard.vue', () => ({
  default: { name: 'StyleMatchCard', template: '<div />' },
}))

// --------------------------------------------------------------------------
// The API
// --------------------------------------------------------------------------

type Row = Record<string, any>
type Segment = 'fermentables' | 'hops' | 'yeasts' | 'miscs'

interface Sent {
  method: string
  url: string
  body: any
}

let recipe: Row
let library: Partial<Record<Segment, Row[]>>
let sent: Sent[]
let refusal: { method: string; status: number; body: unknown } | null
let nextId: number

const EMPTY_RECIPE = (): Row => ({
  id: 42,
  name: 'House Pale',
  type: 'All Grain',
  batch_size: 20,
  boil_time: 60,
  og: 1.05,
  fg: 1.01,
  ibu: null,
  est_color: null,
  is_batch: false,
  fermentables: [],
  hops: [],
  yeasts: [],
  miscs: [],
})

const STORED: Record<Segment, Row> = {
  fermentables: {
    id: 3, recipe_id: 42, name: 'Pale Ale Malt', type: 'Grain', amount: 4.5,
    color: 3.0456, origin: 'UK', stock_item_id: 17,
  },
  hops: {
    id: 5, recipe_id: 42, name: 'Fuggle', amount: 28, alpha: 4.5, use: 'Boil', time: 60,
    form: 'Pellet', origin: 'UK', notes: 'Earthy', display_amount: '28 g',
  },
  yeasts: {
    id: 7, recipe_id: 42, name: 'S-04', type: 'Ale', form: 'Dry', amount: 1,
    amount_is_weight: false, attenuation: 75, laboratory: 'Fermentis',
  },
  miscs: {
    id: 9, recipe_id: 42, name: 'Irish Moss', type: 'Fining', use: 'Boil', time: 15,
    amount: 5, amount_is_weight: true, display_amount: '5 g', use_for: 'Clarity',
  },
}

const FULL_RECIPE = (): Row => ({
  ...EMPTY_RECIPE(),
  ibu: 22,
  est_color: 3.5,
  fermentables: [{ ...STORED.fermentables }],
  hops: [{ ...STORED.hops }],
  yeasts: [{ ...STORED.yeasts }],
  miscs: [{ ...STORED.miscs }],
})

/** What the real server recomputes after a hop or malt change (fixed figures). */
function recompute(segment: Segment) {
  if (segment === 'hops') recipe.ibu = recipe.hops.length ? 10 * recipe.hops.length + 30 : null
  if (segment === 'fermentables') recipe.est_color = recipe.fermentables.length ? 5 : null
}

const reply = (status: number, body?: unknown) =>
  ({
    ok: status < 400,
    status,
    statusText: status < 400 ? 'OK' : 'Unprocessable Entity',
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => body,
    text: async () => JSON.stringify(body ?? ''),
  }) as unknown as Response

function installServer() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown, init: RequestInit = {}) => {
      const url = String(input)
      const method = (init.method || 'GET').toUpperCase()
      const body = init.body ? JSON.parse(String(init.body)) : undefined
      sent.push({ method, url, body })

      if (refusal && refusal.method === method) return reply(refusal.status, refusal.body)

      const lib = /\/api\/library\/(\w+)\?/.exec(url)
      if (lib) return reply(200, library[lib[1] as Segment] ?? [])

      const ing = /\/api\/recipes\/42\/ingredients\/(\w+)(?:\/(\d+))?$/.exec(url)
      if (ing) {
        const segment = ing[1] as Segment
        const id = ing[2] ? Number(ing[2]) : null
        const rows: Row[] = recipe[segment]
        if (method === 'POST') {
          const row = { ...body, id: nextId++, recipe_id: 42 }
          rows.push(row)
          recompute(segment)
          return reply(201, row)
        }
        const index = rows.findIndex((r) => r.id === id)
        if (method === 'PUT') {
          rows[index] = { ...body, id, recipe_id: 42 }
          recompute(segment)
          return reply(200, rows[index])
        }
        if (method === 'DELETE') {
          rows.splice(index, 1)
          recompute(segment)
          return reply(204)
        }
      }
      if (/\/api\/recipes\/42$/.test(url)) return reply(200, JSON.parse(JSON.stringify(recipe)))
      if (method === 'POST' && /\/api\/recipes$/.test(url)) return reply(201, { id: 77, ...body })
      return reply(200, [])
    })
  )
}

// --------------------------------------------------------------------------
// Mounting
// --------------------------------------------------------------------------

const STUBS: Record<string, any> = [
  'Icon', 'BeerGlass', 'RecipeBlock', 'StyleBlock', 'MashBlock', 'WaterBlock',
  'FermentationBlock', 'EquipmentBlock', 'NotesBlock', 'OwnerBadge', 'OwnerReassign',
  'IngredientLinkDialog', 'YeastPitchCalculator', 'ScaleRecipeSheet',
].reduce<Record<string, any>>((acc, name) => {
  acc[name] = { name, template: '<div />' }
  return acc
}, {})
STUBS.NuxtLink = { name: 'NuxtLink', props: ['to'], template: '<a :href="to"><slot /></a>' }

let wrapper: VueWrapper<any> | null = null
let query: Record<string, string> = {}

/** Radix moves focus and settles dialogs on timers. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

async function mountPage(opts: { edit?: boolean; viewer?: boolean } = {}) {
  query = opts.edit ? { edit: '1' } : {}
  vi.stubGlobal('useRoute', () => ({ path: '/recipes/42', params: { id: '42' }, query, fullPath: '/recipes/42' }))
  vi.stubGlobal('useRouter', () => router)
  vi.stubGlobal('useCurrentUser', () => ({
    isAdmin: ref(false),
    readOnly: ref(!!opts.viewer),
    loaded: ref(true),
    load: vi.fn(),
    user: ref(null),
  }))
  wrapper = mount(RecipeDetail, {
    attachTo: document.body,
    global: {
      stubs: STUBS,
      components: { Badge, Button, FermentablesBlock, HopsBlock, MiscsBlock, YeastBlock, RecipeIngredientRowActions },
    },
  })
  await settle()
  return wrapper
}

const $ = <T extends Element = HTMLElement>(selector: string) => document.body.querySelector<T>(selector)
const $$ = (selector: string) => [...document.body.querySelectorAll<HTMLElement>(selector)]
const dialog = () => $('[role="dialog"]')

async function click(selector: string) {
  const el = $(selector)
  if (!el) throw new Error(`nothing matches ${selector}`)
  el.click()
  await settle()
}

/** Types into a box (or picks an option) of the open ingredient dialog. */
async function fill(field: string, value: string) {
  const el = dialog()?.querySelector<HTMLInputElement | HTMLSelectElement>(`[id$="-${field}"]`)
  if (!el) throw new Error(`no ${field} box in the dialog`)
  el.value = value
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input'))
  await flushPromises()
}

const boxValue = (field: string) =>
  dialog()?.querySelector<HTMLInputElement>(`[id$="-${field}"]`)?.value

async function saveDialog() {
  await click('[data-testid="ingredient-save"]')
}

/** Presses a button of the open "Are you sure?" dialog. */
async function answer(label: 'Remove' | 'Cancel') {
  const box = $('[role="alertdialog"]')
  if (!box) throw new Error('no confirm dialog is open')
  const button = [...box.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await settle()
}

const writes = () => sent.filter((s) => s.method !== 'GET')
const reads = () => sent.filter((s) => s.method === 'GET' && /\/api\/recipes\/42$/.test(s.url)).length
const vital = (label: string) =>
  $$('.text-center').find((el) => el.textContent?.includes(label))?.textContent?.replace(label, '').trim()

beforeEach(() => {
  recipe = EMPTY_RECIPE()
  library = {}
  sent = []
  refusal = null
  nextId = 100
  router.push.mockClear()
  router.replace.mockClear()
  specGlobals.clearNuxtState?.()
  useToast().clear()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: '/api',
    normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '') || '/',
    buildUrl: (p: string) => `/api${(p.startsWith('/') ? p : `/${p}`).replace(/^\/api(?=\/|$)/, '')}`,
  }))
  installServer()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  useToast().clear()
  document.body.innerHTML = ''
})

// --------------------------------------------------------------------------
// Adding
// --------------------------------------------------------------------------

describe('adding an ingredient', () => {
  it('adds a hop, re-reads the recipe and shows the IBU the server worked out', async () => {
    await mountPage({ edit: true })
    expect(vital('IBU')).toBe('--')

    await click('[data-testid="ingredient-add-hop"]')
    expect(dialog()?.textContent).toContain('Add hop')
    await fill('name', 'Magnum')
    await fill('amount', '20')
    await fill('alpha', '12.5')
    await fill('use', 'First Wort')
    await fill('time', '60')
    const before = reads()
    await saveDialog()

    const post = writes()[0]
    expect(post.method).toBe('POST')
    expect(post.url).toBe('/api/recipes/42/ingredients/hops')
    expect(post.body).toMatchObject({ name: 'Magnum', amount: 20, alpha: 12.5, use: 'First Wort', time: 60, form: 'Pellet' })
    expect(reads()).toBe(before + 1)
    expect(dialog()).toBeNull()
    expect($('[data-testid="ingredient-edit-hop-100"]')).not.toBeNull()
    expect(vital('IBU')).toBe('40')
    expect(useToast().toasts.value.map((t) => t.message)).toContain('Added Magnum')
  })

  it('adds a fermentable with its colour in EBC, stored as SRM, and shows the new colour', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    expect(dialog()?.textContent).toContain('Colour (EBC)')
    await fill('name', 'Pale Ale Malt')
    await fill('amount', '4.5')
    await fill('colour', '7')
    await fill('yield', '80')
    await saveDialog()

    const post = writes()[0]
    expect(post.url).toBe('/api/recipes/42/ingredients/fermentables')
    expect(post.body).toMatchObject({ name: 'Pale Ale Malt', amount: 4.5, type: 'Grain', yield_: 80 })
    expect(post.body.color).toBeCloseTo(7 / EBC_PER_SRM, 6)
    expect(vital('EBC')).toBe(String(Math.round(5 * EBC_PER_SRM)))
  })

  it('adds a yeast, with the unit of its amount', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-yeast"]')
    await fill('name', 'US-05')
    await fill('attenuation', '78')
    await fill('amount', '2')
    await saveDialog()

    expect(writes()[0]).toMatchObject({
      method: 'POST',
      url: '/api/recipes/42/ingredients/yeasts',
      body: { name: 'US-05', type: 'Ale', form: 'Dry', attenuation: 78, amount: 2, amount_is_weight: false },
    })
    expect(writes()[0].body).not.toHaveProperty('display_amount')
    expect($('[data-testid="ingredient-edit-yeast-100"]')).not.toBeNull()
    expect(document.body.textContent).toContain('2 pkg')
  })

  it('adds a misc', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-misc"]')
    await fill('name', 'Whirlfloc')
    await fill('amount', '1')
    await fill('unit', 'items')
    await fill('type', 'Fining')
    await fill('time', '15')
    await saveDialog()

    expect(writes()[0]).toMatchObject({
      method: 'POST',
      url: '/api/recipes/42/ingredients/miscs',
      body: { name: 'Whirlfloc', amount: 1, type: 'Fining', use: 'Boil', time: 15, display_amount: '1 item' },
    })
    expect($('[data-testid="ingredient-edit-misc-100"]')).not.toBeNull()
  })

  it('takes a colour in SRM when that is the brewer unit', async () => {
    useUserPreferences().preferences.value.colorUnit = 'srm'
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    expect(dialog()?.textContent).toContain('Colour (SRM)')
    await fill('name', 'Munich')
    await fill('colour', '10')
    await saveDialog()
    expect(writes()[0].body.color).toBe(10)
  })
})

// --------------------------------------------------------------------------
// Editing
// --------------------------------------------------------------------------

describe('editing an ingredient', () => {
  beforeEach(() => {
    recipe = FULL_RECIPE()
  })

  it('edits a hop: the stored row is sent back with the change, and the IBU is re-read', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-edit-hop-5"]')
    expect(dialog()?.textContent).toContain('Edit hop')
    expect(boxValue('amount')).toBe('28')
    expect(boxValue('alpha')).toBe('4.5')
    await fill('amount', '40')
    await saveDialog()

    const put = writes()[0]
    expect(put.method).toBe('PUT')
    expect(put.url).toBe('/api/recipes/42/ingredients/hops/5')
    expect(put.body).toMatchObject({ name: 'Fuggle', amount: 40, alpha: 4.5, origin: 'UK', notes: 'Earthy', display_amount: null })
    expect(put.body).not.toHaveProperty('id')
    expect(put.body).not.toHaveProperty('recipe_id')
    expect(vital('IBU')).toBe('40')
  })

  it('edits a fermentable without touching its stored colour', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-edit-fermentable-3"]')
    expect(boxValue('colour')).toBe('6')
    await fill('amount', '5')
    await saveDialog()

    const put = writes()[0]
    expect(put.url).toBe('/api/recipes/42/ingredients/fermentables/3')
    expect(put.body).toMatchObject({ amount: 5, color: 3.0456, origin: 'UK', stock_item_id: 17 })
  })

  it('edits a yeast', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-edit-yeast-7"]')
    expect(boxValue('attenuation')).toBe('75')
    await fill('attenuation', '80')
    await saveDialog()
    expect(writes()[0]).toMatchObject({
      method: 'PUT',
      url: '/api/recipes/42/ingredients/yeasts/7',
      body: { name: 'S-04', attenuation: 80, laboratory: 'Fermentis', amount: 1, amount_is_weight: false },
    })
  })

  it('edits a misc', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-edit-misc-9"]')
    expect(boxValue('unit')).toBe('g')
    await fill('amount', '10')
    await saveDialog()
    expect(writes()[0]).toMatchObject({
      method: 'PUT',
      url: '/api/recipes/42/ingredients/miscs/9',
      body: { name: 'Irish Moss', amount: 10, amount_is_weight: true, display_amount: '10 g', use_for: 'Clarity' },
    })
  })
})

// --------------------------------------------------------------------------
// Removing
// --------------------------------------------------------------------------

describe('removing an ingredient', () => {
  beforeEach(() => {
    recipe = FULL_RECIPE()
  })

  it.each([
    ['fermentable', 'fermentables', 3, 'Pale Ale Malt'],
    ['hop', 'hops', 5, 'Fuggle'],
    ['yeast', 'yeasts', 7, 'S-04'],
    ['misc', 'miscs', 9, 'Irish Moss'],
  ])('removes a %s after asking in the app', async (kind, segment, id, name) => {
    const nativeConfirm = vi.fn(() => true)
    vi.stubGlobal('confirm', nativeConfirm)
    await mountPage({ edit: true })
    await click(`[data-testid="ingredient-remove-${kind}-${id}"]`)

    expect($('[role="alertdialog"]')?.textContent).toContain(`Remove ${name}?`)
    expect(writes()).toEqual([])
    await answer('Remove')

    expect(writes()).toEqual([
      { method: 'DELETE', url: `/api/recipes/42/ingredients/${segment}/${id}`, body: undefined },
    ])
    expect($(`[data-testid="ingredient-edit-${kind}-${id}"]`)).toBeNull()
    expect(nativeConfirm).not.toHaveBeenCalled()
  })

  it('sends nothing when the question is cancelled', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-remove-hop-5"]')
    await answer('Cancel')
    expect(writes()).toEqual([])
    expect($('[data-testid="ingredient-edit-hop-5"]')).not.toBeNull()
  })
})

// --------------------------------------------------------------------------
// Who sees what
// --------------------------------------------------------------------------

describe('who may change the ingredients', () => {
  it('shows a viewer no add, edit or remove control, even at ?edit=1', async () => {
    recipe = FULL_RECIPE()
    await mountPage({ edit: true, viewer: true })
    expect($$('[data-testid^="ingredient-add-"]')).toEqual([])
    expect($$('[data-testid^="ingredient-edit-"]')).toEqual([])
    expect($$('[data-testid^="ingredient-remove-"]')).toEqual([])
    expect(document.body.textContent).toContain('Fuggle')
  })

  it('tells a viewer an empty recipe has no ingredients, without offering to add any', async () => {
    await mountPage({ viewer: true })
    expect($('[data-testid="ingredients-empty"]')?.textContent).toContain('no ingredients yet')
    expect($('[data-testid="ingredients-start-editing"]')).toBeNull()
  })

  it('offers a writer the way in from an empty recipe, and shows no row controls outside edit mode', async () => {
    await mountPage()
    expect($$('[data-testid^="ingredient-add-"]')).toEqual([])
    await click('[data-testid="ingredients-start-editing"]')
    expect(router.replace).toHaveBeenCalledWith({ path: '/recipes/42', query: { edit: '1' } })
    expect($$('[data-testid^="ingredient-add-"]').length).toBe(4)
  })
})

// --------------------------------------------------------------------------
// Validation
// --------------------------------------------------------------------------

describe('a refused ingredient', () => {
  it('needs a name before anything is sent', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-misc"]')
    await saveDialog()
    expect($('[data-testid="ingredient-error"]')?.textContent).toContain('Give the ingredient a name.')
    expect(writes()).toEqual([])
    expect(dialog()).not.toBeNull()
  })

  it('shows the server refusal in the dialog, which keeps what was typed', async () => {
    refusal = {
      method: 'POST',
      status: 422,
      body: { detail: [{ loc: ['body', 'alpha'], msg: 'Input should be less than or equal to 100', type: 'less_than_equal' }] },
    }
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-hop"]')
    await fill('name', 'Magnum')
    await fill('alpha', '120')
    const before = reads()
    await saveDialog()

    expect($('[data-testid="ingredient-error"]')?.textContent).toContain('Alpha: Input should be less than or equal to 100')
    expect(dialog()).not.toBeNull()
    expect(boxValue('alpha')).toBe('120')
    expect(reads()).toBe(before)
  })

  it('says so in a toast when a removal is refused', async () => {
    recipe = FULL_RECIPE()
    refusal = { method: 'DELETE', status: 409, body: { detail: 'This is the recipe a batch was brewed from.' } }
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-remove-hop-5"]')
    await answer('Remove')
    expect(useToast().toasts.value.map((t) => t.message)).toContain(
      'Fuggle was not removed: This is the recipe a batch was brewed from.'
    )
    expect($('[data-testid="ingredient-edit-hop-5"]')).not.toBeNull()
  })
})

// --------------------------------------------------------------------------
// The ingredient library
// --------------------------------------------------------------------------

describe('the ingredient library', () => {
  it('suggests its entries and prefills from the one picked', async () => {
    library = { hops: [{ id: 1, name: 'Citra', alpha_acid_typical: 12, form: 'pellet' }] }
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-hop"]')

    const options = [...(dialog()?.querySelectorAll('datalist option') ?? [])].map((o) => o.getAttribute('value'))
    expect(options).toEqual(['Citra'])
    expect(sent.some((s) => s.url.startsWith('/api/library/hops?active_only=true'))).toBe(true)

    await fill('name', 'Citra')
    expect(boxValue('alpha')).toBe('12')
    // Still editable after the prefill.
    await fill('alpha', '13.1')
    await fill('amount', '30')
    await saveDialog()
    expect(writes()[0].body).toMatchObject({ name: 'Citra', alpha: 13.1, amount: 30, form: 'Pellet' })
  })

  it('takes any name when the library is empty, as on a fresh install', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-yeast"]')
    expect(dialog()?.querySelector('datalist')).toBeNull()
    await fill('name', 'House Kveik')
    await saveDialog()
    expect(writes()[0].body.name).toBe('House Kveik')
  })
})

// --------------------------------------------------------------------------
// The new-recipe form
// --------------------------------------------------------------------------

describe('creating a recipe', () => {
  it('has no ingredient boxes, and opens the new recipe once it is saved', async () => {
    wrapper = mount(NewRecipe, {
      global: { stubs: { Loading: true, NuxtLink: { template: '<a><slot /></a>' } } },
    })
    await flushPromises()
    for (const box of ['fermentables', 'hops', 'miscs', 'yeasts']) {
      expect(wrapper.find(`label[for="${box}"]`).exists()).toBe(false)
    }
    expect(wrapper.find('[data-testid="new-recipe-ingredients-note"]').exists()).toBe(true)

    await wrapper.find('input#name').setValue('Fresh Pale')
    await wrapper.find('select#type').setValue('All Grain')
    await wrapper.find('input#batch_size').setValue('20')
    await wrapper.find('input#boil_time').setValue('60')
    const save = wrapper.findAll('button').find((b) => /Save Recipe/.test(b.text()))
    await save!.trigger('click')
    await flushPromises()

    const post = writes().find((s) => s.url === '/api/recipes')
    expect(post?.body).not.toHaveProperty('hops')
    expect(router.replace).toHaveBeenCalledWith('/recipes/77')
    expect(router.back).not.toHaveBeenCalled()
  })
})
