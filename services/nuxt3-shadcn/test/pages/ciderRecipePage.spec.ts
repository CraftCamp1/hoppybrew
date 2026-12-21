/**
 * The recipe page for a cider recipe (docs/beverage-types.md).
 *
 * A cider has a must instead of a grain bill: juice in litres with its
 * gravity, sugar and sweeteners by weight, additives, yeast. It has no hops,
 * no IBU and no colour, its style is matched against cider styles, and a
 * juice whose label lists a preservative is warned about. A batch cannot be
 * started from it in the app yet. A beer recipe's page is what it was.
 *
 * The real page, blocks and ingredient dialog run over a small in-memory API,
 * as in recipeIngredientEditor.spec.ts; the radix dialog portals into
 * `document.body`, so it is looked for there.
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
import RecipeDetailActionBar from '@/components/recipe/detail/RecipeDetailActionBar.vue'
import { useRecipes } from '@/composables/useRecipes'
import { useToast } from '@/composables/useToast'
import { PRESERVATIVE_WARNING } from '@/lib/must'
import RecipeDetail from '@/pages/recipes/[id]/index.vue'
import { specGlobals } from '../utils/specGlobals'

specGlobals.useRecipes = useRecipes
specGlobals.useHead = (): void => undefined

const router = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => router,
  useRoute: () => ({ path: '/recipes/42', params: { id: '42' }, query: {} }),
}))
// The style matcher makes its own request; here it shows what it was given.
vi.mock('@/components/recipe/StyleMatchCard.vue', () => ({
  default: {
    name: 'StyleMatchCard',
    props: ['beverageType', 'recipeIbu', 'recipeEbc', 'recipeOg', 'characterSignals'],
    template:
      '<div data-testid="style-match" :data-beverage="beverageType" :data-ibu="String(recipeIbu)" ' +
      ':data-ebc="String(recipeEbc)" :data-og="String(recipeOg)" />',
  },
}))

type Row = Record<string, any>
type Segment = 'fermentables' | 'hops' | 'yeasts' | 'miscs'

let recipe: Row
let library: Partial<Record<Segment, Row[]>>
let sent: Array<{ method: string; url: string; body: any }>
let nextId: number

const CIDER = (): Row => ({
  id: 42,
  name: 'Dry House Cider',
  beverage_type: 'cider',
  type: null,
  batch_size: 20,
  boil_time: null,
  og: null,
  fg: null,
  est_og: null,
  est_fg: null,
  est_abv: null,
  ibu: null,
  est_color: null,
  is_batch: false,
  fermentables: [],
  hops: [],
  yeasts: [],
  miscs: [],
})

const BEER = (): Row => ({
  ...CIDER(),
  name: 'House Pale',
  beverage_type: 'beer',
  type: 'All Grain',
  boil_time: 60,
  og: 1.05,
  fg: 1.01,
  ibu: 22,
  est_color: 3.5,
  fermentables: [{ id: 3, recipe_id: 42, name: 'Pale Ale Malt', type: 'Grain', amount: 4.5, color: 3 }],
})

const JUICE = (overrides: Row = {}): Row => ({
  id: 3, recipe_id: 42, name: 'Apple juice', type: 'Juice', amount: 20, amount_is_weight: false,
  potential: 1.047, pasteurised: true, has_preservatives: false, ...overrides,
})

const reply = (status: number, body?: unknown) =>
  ({
    ok: status < 400,
    status,
    statusText: 'OK',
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

      const lib = /\/api\/library\/(\w+)\?/.exec(url)
      if (lib) return reply(200, library[lib[1] as Segment] ?? [])

      const ing = /\/api\/recipes\/42\/ingredients\/(\w+)(?:\/(\d+))?$/.exec(url)
      if (ing) {
        const rows: Row[] = recipe[ing[1]]
        const id = ing[2] ? Number(ing[2]) : null
        if (method === 'POST') {
          const row = { ...body, id: nextId++, recipe_id: 42 }
          rows.push(row)
          // What the real server works out from a must (fixed figures here).
          if (ing[1] === 'fermentables') Object.assign(recipe, { est_og: 1.047, est_fg: 1.0, est_abv: 6.17 })
          return reply(201, row)
        }
        const index = rows.findIndex((r) => r.id === id)
        if (method === 'PUT') {
          rows[index] = { ...body, id, recipe_id: 42 }
          return reply(200, rows[index])
        }
      }
      if (/\/api\/recipes\/42$/.test(url)) return reply(200, JSON.parse(JSON.stringify(recipe)))
      return reply(200, [])
    })
  )
}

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

/** Radix moves focus and settles dialogs on timers. */
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  await flushPromises()
}

async function mountPage(opts: { edit?: boolean } = {}) {
  const query = opts.edit ? { edit: '1' } : {}
  vi.stubGlobal('useRoute', () => ({ path: '/recipes/42', params: { id: '42' }, query, fullPath: '/recipes/42' }))
  vi.stubGlobal('useRouter', () => router)
  vi.stubGlobal('useCurrentUser', () => ({
    isAdmin: ref(false),
    readOnly: ref(false),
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
const field = <T extends HTMLElement = HTMLInputElement>(name: string) =>
  dialog()?.querySelector<T>(`[id$="-${name}"]`) ?? null

async function click(selector: string) {
  const el = $(selector)
  if (!el) throw new Error(`nothing matches ${selector}`)
  el.click()
  await settle()
}

async function fill(name: string, value: string) {
  const el = field<HTMLInputElement | HTMLSelectElement>(name)
  if (!el) throw new Error(`no ${name} box in the dialog`)
  el.value = value
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input'))
  await flushPromises()
}

async function tick(name: string) {
  const el = field(name)
  if (!el) throw new Error(`no ${name} checkbox in the dialog`)
  el.checked = true
  el.dispatchEvent(new Event('change'))
  await flushPromises()
}

/** The choices of a select, without the blank one some of them lead with. */
const options = (name: string) =>
  [...(field<HTMLSelectElement>(name)?.options ?? [])].map((option) => option.value).filter(Boolean)
const writes = () => sent.filter((s) => s.method !== 'GET')
const headings = () => $$('h3').map((h) => h.textContent?.trim())

beforeEach(() => {
  recipe = CIDER()
  library = {}
  sent = []
  nextId = 100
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

describe('a cider recipe', () => {
  it('says it is a cider, and has no IBU, colour, boil or efficiency', async () => {
    recipe.fermentables = [JUICE()]
    Object.assign(recipe, { est_og: 1.047, est_fg: 1.0, est_abv: 6.17 })
    await mountPage()

    expect($('[data-testid="beverage-type-badge-cider"]')).not.toBeNull()
    expect($('[data-testid="vital-og"]')?.textContent).toContain('1.047')
    expect($('[data-testid="vital-fg"]')?.textContent).toContain('1.000')
    expect($('[data-testid="vital-abv"]')?.textContent).toContain('6.2')
    expect($('[data-testid="vital-ibu"]')).toBeNull()
    expect($('[data-testid="vital-colour"]')).toBeNull()
    expect($('[data-testid="parameters-colour"]')).toBeNull()
    const page = document.body.textContent ?? ''
    for (const beerOnly of ['Boil Time', 'Efficiency', 'IBU']) expect(page, beerOnly).not.toContain(beerOnly)
  })

  it('lists the must and the additives under their own names, and no hops', async () => {
    recipe.fermentables = [JUICE(), { id: 4, name: 'Honey', type: 'Sugar', amount: 1.5, amount_is_weight: true, yield_: 76 }]
    await mountPage({ edit: true })

    expect(headings()).toEqual(expect.arrayContaining(['Juice and sugars', 'Additives']))
    expect(headings()).not.toContain('Fermentables')
    expect(headings()).not.toContain('Hops')
    expect($('[data-testid="ingredient-add-hop"]')).toBeNull()
    expect($('[data-testid="ingredient-add-fermentable"]')?.textContent).toContain('Add juice or sugar')
    expect($('[data-testid="ingredient-add-misc"]')?.textContent).toContain('Add additive')

    const block = document.body.textContent ?? ''
    expect(block).toContain('20 L')
    expect(block).toContain('SG 1.047')
    expect(block).toContain('1.5 kg')
    expect(block).toContain('76% sugar')
    expect(block).toContain('pasteurised')
    expect($('[data-testid="must-totals"]')?.textContent).toContain('20.0 L juice, 1.50 kg weighed')
    expect($('[data-testid="ingredients-edit-note"]')?.textContent).toContain('ferment out completely')
  })

  it('still shows the hops of a recipe that has some, without offering more', async () => {
    // A hopped cider imported from elsewhere keeps what it has.
    recipe.hops = [{ id: 5, name: 'Citra', amount: 20, use: 'Dry Hop', time: 3 }]
    await mountPage({ edit: true })
    expect(headings()).toContain('Hops')
    expect(document.body.textContent).toContain('Citra')
  })

  it('is matched against cider styles, on its gravities alone', async () => {
    Object.assign(recipe, { est_og: 1.047, ibu: 12, est_color: 4 })
    await mountPage()
    const match = $('[data-testid="style-match"]')!
    expect(match.dataset.beverage).toBe('cider')
    expect(match.dataset.og).toBe('1.047')
    expect(match.dataset.ibu).toBe('undefined')
    expect(match.dataset.ebc).toBe('undefined')
  })

  it('cannot be brewed from the app yet, and says when', async () => {
    const page = await mountPage()
    const hint = page.findComponent(RecipeDetailActionBar).props('brewBlockedHint')
    expect(hint).toBe('Brewing a cider recipe is coming in the next release.')
  })
})

describe('adding to a must', () => {
  it('adds a juice in litres with its gravity and what its label says', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    expect(dialog()?.textContent).toContain('Add juice')
    expect(options('type')).toEqual(['Juice', 'Sugar'])
    expect(dialog()?.textContent).toContain('Amount (L)')
    expect(dialog()?.textContent).not.toContain('Colour')
    expect(dialog()?.textContent).not.toContain('Yield')

    await fill('name', 'Apple juice')
    await fill('amount', '20')
    await fill('potential', '1.047')
    await tick('pasteurised')
    await click('[data-testid="ingredient-save"]')

    const post = writes()[0]
    expect(post.url).toBe('/api/recipes/42/ingredients/fermentables')
    expect(post.body).toMatchObject({
      name: 'Apple juice', type: 'Juice', amount: 20, amount_is_weight: false, potential: 1.047,
      pasteurised: true, has_preservatives: false,
    })
    // The page shows what the server worked out from it.
    expect($('[data-testid="vital-og"]')?.textContent).toContain('1.047')
    expect($('[data-testid="recipe-preservative-warning"]')).toBeNull()
  })

  it('takes the gravity in Brix', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    await fill('name', 'Pressed juice')
    await fill('amount', '10')
    await fill('gravity-unit', 'Brix')
    await fill('potential', '12.4')
    await click('[data-testid="ingredient-save"]')
    expect(writes()[0].body).toMatchObject({ potential: 1.0501, amount_is_weight: false })
  })

  it('warns in the dialog, on the row and on the recipe when the juice has preservatives', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    expect($('[data-testid="ingredient-preservative-warning"]')).toBeNull()
    await fill('name', 'Shop juice')
    await fill('amount', '5')
    await tick('preservatives')
    const inDialog = $('[data-testid="ingredient-preservative-warning"]')
    expect(inDialog?.textContent).toContain('fermentation may not start')
    await click('[data-testid="ingredient-save"]')

    expect(writes()[0].body).toMatchObject({ has_preservatives: true })
    const onRecipe = $('[data-testid="recipe-preservative-warning"]')
    expect(onRecipe?.textContent).toContain('Shop juice')
    expect(onRecipe?.textContent).toContain(PRESERVATIVE_WARNING)
    expect($('[data-testid="preservatives-100"]')?.getAttribute('title')).toBe(PRESERVATIVE_WARNING)
  })

  it('adds a sweetener by weight that the yeast leaves alone', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    await fill('type', 'Sugar')
    expect(dialog()?.textContent).toContain('Add sugar or sweetener')
    expect(dialog()?.textContent).toContain('Amount (kg)')
    expect(field('pasteurised')).toBeNull()
    await fill('name', 'Lactose')
    await fill('amount', '0.3')
    await fill('yield', '100')
    await tick('not-fermentable')
    await click('[data-testid="ingredient-save"]')

    expect(writes()[0].body).toMatchObject({
      name: 'Lactose', type: 'Sugar', amount: 0.3, amount_is_weight: true, yield_: 100,
      not_fermentable: true, pasteurised: null, has_preservatives: null,
    })
    expect(document.body.textContent).toContain('not fermented')
  })

  it('suggests the juices and sugars of the library, not the malts', async () => {
    library = {
      fermentables: [
        { id: 1, name: 'Apple juice (fresh pressed)', type: 'Juice', potential: 1.05 },
        { id: 2, name: 'Pilsner malt', type: 'Grain', yield_percent: 81 },
        { id: 3, name: 'Erythritol', type: 'Sugar' },
      ],
    }
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    const suggested = [...(dialog()?.querySelectorAll('datalist option') ?? [])].map((o) => o.getAttribute('value'))
    expect(suggested).toEqual(['Apple juice (fresh pressed)', 'Erythritol'])

    await fill('name', 'Apple juice (fresh pressed)')
    expect(field('potential')?.value).toBe('1.05')
  })

  it('offers the uses and the kinds of additive a cider has', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-misc"]')
    expect(dialog()?.textContent).toContain('Add additive')
    expect(options('use')).toEqual(['Must', 'Primary', 'Secondary', 'Stabilise', 'Bottling'])
    expect(options('type')).toEqual(expect.arrayContaining(['Nutrient', 'Enzyme', 'Stabiliser', 'Acid', 'Tannin']))
    expect(options('type')).not.toContain('Water Agent')

    await fill('name', 'Pectic enzyme')
    await fill('type', 'Enzyme')
    await fill('amount', '2')
    await click('[data-testid="ingredient-save"]')
    expect(writes()[0].url).toBe('/api/recipes/42/ingredients/miscs')
    expect(writes()[0].body).toMatchObject({ name: 'Pectic enzyme', type: 'Enzyme', use: 'Must' })
  })

  it('opens a stored juice with its gravity and flags', async () => {
    recipe.fermentables = [JUICE({ has_preservatives: true })]
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-edit-fermentable-3"]')
    expect(dialog()?.textContent).toContain('Edit juice')
    expect(field('amount')?.value).toBe('20')
    expect(field('potential')?.value).toBe('1.047')
    expect(field('pasteurised')?.checked).toBe(true)
    expect(field('preservatives')?.checked).toBe(true)
    expect($('[data-testid="ingredient-preservative-warning"]')).not.toBeNull()
  })
})

describe('a beer recipe, as before', () => {
  beforeEach(() => {
    recipe = BEER()
  })

  it('has its hops, IBU and colour, and no beverage badge or cider wording', async () => {
    await mountPage({ edit: true })
    expect($('[data-testid^="beverage-type-badge"]')).toBeNull()
    expect($('[data-testid="vital-ibu"]')).not.toBeNull()
    expect($('[data-testid="vital-colour"]')).not.toBeNull()
    expect(headings()).toEqual(expect.arrayContaining(['Fermentables', 'Hops', 'Miscellaneous']))
    expect($('[data-testid="ingredient-add-hop"]')).not.toBeNull()
    expect($('[data-testid="ingredient-add-fermentable"]')?.textContent).toContain('Add fermentable')
    expect($('[data-testid="ingredient-add-misc"]')?.textContent).toContain('Add misc')
    expect($('[data-testid="must-totals"]')).toBeNull()
    expect($('[data-testid="ingredients-edit-note"]')?.textContent).toContain('the IBU and the colour')
    expect($('[data-testid="recipe-preservative-warning"]')).toBeNull()
  })

  it('is matched against beer styles with its IBU and colour, and can be brewed', async () => {
    const page = await mountPage()
    const match = $('[data-testid="style-match"]')!
    expect(match.dataset.beverage).toBe('beer')
    expect(match.dataset.ibu).toBe('22')
    expect(match.dataset.ebc).not.toBe('undefined')
    expect(page.findComponent(RecipeDetailActionBar).props('brewBlockedHint')).toBe('')
  })

  it('opens the grain dialog it always had', async () => {
    await mountPage({ edit: true })
    await click('[data-testid="ingredient-add-fermentable"]')
    expect(dialog()?.textContent).toContain('Add fermentable')
    expect(dialog()?.textContent).toContain('Colour (EBC)')
    expect(options('type')).toEqual(['Grain', 'Sugar', 'Extract', 'Dry Extract', 'Adjunct'])
    expect(field('pasteurised')).toBeNull()
    await fill('name', 'Munich')
    await fill('amount', '1')
    await click('[data-testid="ingredient-save"]')
    const body = writes()[0].body
    expect(body).toMatchObject({ name: 'Munich', type: 'Grain', amount: 1 })
    expect(body).not.toHaveProperty('amount_is_weight')
    expect(body).not.toHaveProperty('has_preservatives')
  })
})
