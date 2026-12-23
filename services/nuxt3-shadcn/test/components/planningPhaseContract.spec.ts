/**
 * What the planning phase (`components/batch/BatchPlanningPhase.vue`) shows,
 * hands its cards and sends, pinned before it was split (#66).
 *
 * The phase is mounted with its real composables, a stubbed `fetch` (every
 * request is logged and answered from made-up data) and a small in-memory
 * ledger behind `useInventoryLedger`. Each card and dialog it places is a
 * recording stub: the snapshot holds the props it is given, and the spec
 * fires the card's events the way the card would. The UI primitives render
 * plain markup, so the phase's own markup (the header, the notes) is in the
 * snapshot as well.
 *
 * It is driven through everything the phase offers: the load, the header's
 * buttons, the info card (save, scale, reset), the style and equipment
 * pickers, the water card, the malt, hop and misc cards (typing, saving, the
 * on-order box, the shopping-list buttons and the three order dialogs), the
 * pairing dialog, the profiles, the yeast and water-profile cards, the notes,
 * a new batch prop, a batch past planning, and a viewer. At each step the
 * snapshot holds the markup, the props that changed, the requests, the ledger
 * calls, the toasts and what the phase emitted. It was recorded with the
 * original file; the split must give the same snapshot.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'

import BatchPlanningPhase from '@/components/batch/BatchPlanningPhase.vue'
import { useBatchNotesBox } from '@/composables/useBatchNotesBox'
import { useBatchEquipmentSelection } from '@/composables/useBatchEquipmentSelection'
import { useToast } from '@/composables/useToast'
import type { PlanningBatch } from '@/composables/batchPlanningPhase/basics'

/** The test setup's stand-ins for Nuxt's shared state. */
const nuxtGlobals = globalThis as unknown as {
  clearNuxtState?: () => void
  useState: (key: string, init: () => unknown) => { value: unknown }
}

const CHILDREN = [
  'BatchInfoCard',
  'BatchStyleComparisonCard',
  'BatchEquipmentProfileCard',
  'EquipmentSelectDialog',
  'WaterVolumesCard',
  'FermentablesCard',
  'HopsCard',
  'MiscCard',
  'WaterProfileCard',
  'BatchWaterAdditionsCard',
  'BatchMashProfileCard',
  'BatchBoilScheduleCard',
  'YeastCard',
  'BatchFermentationProfileCard',
  'ExpectedFlavoursFold',
  'IngredientPairingDialog',
  'StylePickerDialog',
  'FermentableOrderDialog',
  'HopOrderDialog',
  'MiscOrderDialog',
] as const
type Child = (typeof CHILDREN)[number]

const seen = new Map<string, Record<string, unknown>>()
const lastProps = new Map<string, string>()

const describeAttrs = (attrs: Record<string, unknown>) => {
  const props: Record<string, unknown> = {}
  const events: string[] = []
  for (const key of Object.keys(attrs).sort()) {
    const value = attrs[key]
    if (typeof value === 'function') {
      if (/^on[A-Z]|^onUpdate:/.test(key)) events.push(key)
      else props[key] = `fn:${(value as (id: number) => unknown)(3) ?? ''}`
    } else props[key] = value
  }
  return JSON.stringify({ props, events })
}

const recorder = (name: string) =>
  defineComponent({
    name,
    inheritAttrs: false,
    setup(_, { attrs, slots }) {
      return () => {
        seen.set(name, attrs)
        // Folded, it makes nothing of its slot, and the slot loads by itself.
        return h('div', { 'data-stub': name }, name === 'ExpectedFlavoursFold' ? undefined : slots.default?.())
      }
    },
  })

const slot = { template: '<div><slot /></div>' }
const STUBS: Record<string, unknown> = {
  Icon: { props: ['name'], template: '<i class="icon" :data-icon="name"></i>' },
  Card: { props: ['class'], template: '<div class="card"><slot /></div>' },
  CardHeader: slot,
  CardTitle: slot,
  CardContent: slot,
  Button: {
    props: ['variant'],
    emits: ['click'],
    template: '<button :data-variant="variant" @click="$emit(\'click\')"><slot /></button>',
  },
  Textarea: {
    props: ['modelValue', 'readonly', 'placeholder'],
    emits: ['update:modelValue', 'blur'],
    template:
      '<textarea :value="modelValue" :readonly="readonly" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)" @blur="$emit(\'blur\')"></textarea>',
  },
}
for (const name of CHILDREN) STUBS[name] = recorder(name)

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  brewer: 'Made-up Brewer',
  batch_size: 20,
  status: 'planning',
  updated_at: '2026-12-01T10:00:00Z',
  equipment_id: 3,
  planned_og_basis: 'equipment',
  mash_profile_id: 21,
  fermentation_profile_id: 31,
  notes: 'Keep the mash at 66',
  recipe: { id: 70, name: 'Citrus IPA', style: 'American IPA', abv: 6.2, ibu: 55, og: 1.06, fg: 1.012, est_color: 6, boil_time: 75 },
  inventory_fermentables: [
    { id: 31, name: 'Pale Ale Malt', amount: 4.5, color: 3 },
    { id: 32, name: 'Crystal 60', amount: 0.5, color: 60 },
  ],
  inventory_hops: [
    { id: 41, name: 'Magnum', amount: 20, alpha: 12, use: 'Boil', time: 60 },
    { id: 42, name: 'Citra', amount: 45, alpha: 13, use: 'Dry Hop', time: 3 },
  ],
  inventory_miscs: [
    { id: 51, name: 'Irish Moss', amount: 4, unit: 'g', use: 'Boil', time: 15 },
    { id: 52, name: 'Gypsum', amount: 3, unit: 'g', type: 'Water Agent' },
  ],
  ingredient_sourcing: { fermentable: { 'Crystal 60': 501 } },
}

const ROUTES: Record<string, unknown> = {
  'GET /style-guideline-sources': [
    { id: 1, name: 'BJCP 2021', is_active: true },
    { id: 2, name: 'BA 2023', is_active: false },
  ],
  'GET /beer-styles?limit=1000': [
    { id: 11, name: 'American IPA', guideline_source_id: 1, abv_min: 5.5, abv_max: 7.5, ibu_min: 40, ibu_max: 70, og_min: 1.056, og_max: 1.07, fg_min: 1.008, fg_max: 1.014, color_min_ebc: 12, color_max_ebc: 28 },
    { id: 12, name: 'Pale Ale', guideline_source_id: 2, abv_min: 4.5, abv_max: 6.2 },
  ],
  'GET /mash': [
    { id: 21, name: 'Single Infusion' },
    { id: 22, name: 'Step Mash' },
  ],
  'GET /mash/21/steps': [{ id: 1, name: 'Saccharification', step_temp: 66, step_time: 60, type: 'Infusion' }],
  'GET /mash/22/steps': [
    { id: 2, name: 'Protein', step_temp: 52, step_time: 15, type: 'Temperature' },
    { id: 3, name: 'Sacch', step_temp: 67, step_time: 45, type: 'Temperature' },
  ],
  'GET /fermentation-profiles': [
    { id: 31, name: 'Ale 18C', is_pressurized: false },
    { id: 32, name: 'Lager', is_pressurized: true },
  ],
  'GET /fermentation-profiles/31/steps': [{ id: 1, name: 'Primary', step_type: 'primary', temperature: 18, duration_days: 10 }],
  'GET /fermentation-profiles/32/steps': [
    { id: 2, name: 'Primary', step_type: 'primary', temperature: 10, duration_days: 14, pressure: 1 },
    { id: 3, name: 'Lagering', step_type: 'conditioning', temperature: 2, duration_days: 28 },
  ],
  'GET /equipment-profiles': [
    { id: 3, name: 'Kettle 30L', batch_size: 20, boil_size: 26, max_volume: 30, evap_rate: 10, trub_chiller_loss: 1.5, boil_time: 60 },
    { id: 4, name: 'Big Kettle', batch_size: 40, boil_size: 50, max_volume: 60, evap_rate: 12 },
  ],
  'GET /suppliers': { suppliers: [{ id: 1, name: 'Made-up Malts', currency: 'EUR' }] },
  'GET /supplier-products?limit=1000': { products: [
    { id: 501, supplier_id: 1, name: 'Crystal 60 1kg', category: 'fermentable', price: 4.2, package_size: 1, package_unit: 'kg' },
    { id: 502, supplier_id: 1, name: 'Citra 100g', category: 'hop', price: 7.5, package_size: 100, package_unit: 'g' },
    { id: 503, supplier_id: 1, name: 'Irish Moss 50g', category: 'misc', price: 2, package_size: 50, package_unit: 'g' },
  ] },
}

let log: unknown[] = []
let wantedId = 600
let refuse: Set<string> = new Set()

const ledger = () => ({
  fetchStockItems: async (params: unknown) => {
    log.push(['ledger.fetchStockItems', params])
    return [
      { id: 1, name: 'Pale Ale Malt', category: 'fermentable', current_stock: 3, current_stock_unit: 'kg' },
      { id: 2, name: 'Magnum', category: 'hop', current_stock: 50, current_stock_unit: 'g' },
    ]
  },
  fetchWantedItems: async (params: unknown) => {
    log.push(['ledger.fetchWantedItems', params])
    return [{ id: 90, custom_name: 'Crystal 60', category: 'fermentable', quantity: 1, status: 'wanted', product_id: 501 }]
  },
  addToShoppingList: async (body: unknown) => {
    log.push(['ledger.addToShoppingList', body])
    if (refuse.has('add')) throw new Error('Shopping list refused')
    return { id: wantedId++ }
  },
  deleteWantedItem: async (id: number) => {
    log.push(['ledger.deleteWantedItem', id])
  },
  updateWantedItem: async (id: number, body: unknown) => {
    log.push(['ledger.updateWantedItem', id, body])
  },
})

const json = (status: number, body: unknown) =>
  ({
    ok: status < 400,
    status,
    statusText: status < 400 ? 'OK' : 'Refused',
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => body,
    text: async () => JSON.stringify(body),
    clone() {
      return this
    },
  }) as unknown as Response

let currentBatch: Record<string, unknown> = {}

function stubFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = String(input).replace('http://localhost:8000', '')
      const body = init?.body ? JSON.parse(String(init.body)) : undefined
      log.push(['fetch', method, path, body])
      const key = `${method} ${path}`
      if (key in ROUTES) return json(200, ROUTES[key])
      if (method !== 'GET' && path.startsWith('/batches/7')) {
        if (refuse.has('batch')) return json(422, { detail: 'The batch refused it' })
        return json(200, { ...currentBatch, ...(body ?? {}), updated_at: 'saved' })
      }
      return json(404, { detail: 'Not Found' })
    })
  )
}

let wrapper: VueWrapper | null = null

const props = (name: Child) => {
  const attrs = seen.get(name)
  if (!attrs) throw new Error(`${name} was not rendered`)
  return attrs
}

/** Fire one of a card's events, as the card would. */
const fire = async (name: Child, event: string, ...args: unknown[]) => {
  const handler = props(name)[event]
  if (typeof handler !== 'function') throw new Error(`${name} has no ${event}`)
  await (handler as (...a: unknown[]) => unknown)(...args)
  await flushPromises()
}

const box = (value: unknown) => ({ target: { value } }) as unknown as Event

const snap = (label: string) => {
  const changed: Record<string, unknown> = {}
  for (const name of CHILDREN) {
    const attrs = seen.get(name)
    if (!attrs) continue
    const now = describeAttrs(attrs)
    if (lastProps.get(name) !== now) changed[name] = JSON.parse(now)
    lastProps.set(name, now)
  }
  const toasts = useToast().toasts.value.map((t) => [t.variant, t.title ?? null, t.message])
  useToast().clear()
  const out = {
    label,
    html: wrapper?.html(),
    changed,
    log,
    emitted: wrapper?.emitted(),
    toasts,
  }
  log = []
  return out
}

async function mountPhase(batch = structuredClone(BATCH)) {
  currentBatch = batch
  wrapper = mount(BatchPlanningPhase, {
    // A plain record, not a full `Batch` (no recipe_id, created_at): the card
    // reads only the fields it shows.
    props: { batch: batch as unknown as PlanningBatch },
    slots: { 'brew-schedule': '<section class="brew-schedule-slot">schedule</section>' },
    global: { stubs: STUBS as never, components: Object.fromEntries(CHILDREN.map((n) => [n, STUBS[n]])) as never },
  })
  await flushPromises()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  log = []
  wantedId = 600
  refuse = new Set()
  seen.clear()
  lastProps.clear()
  localStorage.clear()
  nuxtGlobals.clearNuxtState?.()
  useToast().clear()
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-12T12:00:00Z'))
  stubFetch()
  // As the real one: `/api` is taken off the front of a path.
  const normalizePath = (path: string) =>
    (path.startsWith('/') ? path : `/${path}`).replace(/^\/api(?=\/|$)/, '') || '/'
  vi.stubGlobal('useApiConfig', () => ({
    apiBaseUrl: 'http://localhost:8000',
    normalizePath,
    buildUrl: (path: string) => `http://localhost:8000${normalizePath(path)}`,
  }))
  vi.stubGlobal('useInventoryLedger', () => ledger())
  vi.stubGlobal('useBatchNotesBox', useBatchNotesBox)
  vi.stubGlobal('useBatchEquipmentSelection', useBatchEquipmentSelection)
  vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => {
    log.push(['console.error', String(args[0])])
  })
  vi.spyOn(console, 'warn').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  nuxtGlobals.clearNuxtState?.()
})

describe('BatchPlanningPhase contract', () => {
  it('loads and wires every card as before', async () => {
    const steps: unknown[] = []
    const w = await mountPhase()
    steps.push(snap('loaded'))

    await w.findAll('button').find((b) => b.text().includes('Start Brew Day'))!.trigger('click')
    steps.push(snap('start brew day'))

    // The info card.
    await fire('BatchInfoCard', 'onUpdate:batchName', 'Citrus IPA v2')
    await fire('BatchInfoCard', 'onUpdate:brewer', 'Another Brewer')
    await fire('BatchInfoCard', 'onSaveInfo')
    steps.push(snap('info saved'))
    await fire('BatchInfoCard', 'onUpdate:targetBatchSize', 25)
    steps.push(snap('size typed'))
    await fire('BatchInfoCard', 'onResetScaling')
    steps.push(snap('size reset'))
    await fire('BatchInfoCard', 'onUpdate:targetBatchSize', 30)
    await fire('BatchInfoCard', 'onApplyScaling')
    steps.push(snap('scaled'))

    // Style picker.
    await fire('BatchStyleComparisonCard', 'onOpenSelector')
    steps.push(snap('style picker open'))
    await fire('StylePickerDialog', 'onToggleSource', 2)
    await fire('StylePickerDialog', 'onSelect', ROUTES['GET /beer-styles?limit=1000'] && (ROUTES['GET /beer-styles?limit=1000'] as unknown[])[1])
    await fire('StylePickerDialog', 'onConfirm')
    steps.push(snap('style picked'))

    // Equipment.
    await fire('BatchEquipmentProfileCard', 'onEdit')
    steps.push(snap('equipment dialog open'))
    await fire('EquipmentSelectDialog', 'onSelect', '4')
    await fire('EquipmentSelectDialog', 'onConfirm')
    steps.push(snap('equipment picked'))
    await fire('EquipmentSelectDialog', 'onUpdate:open', false)

    // Water.
    await fire('WaterVolumesCard', 'onUpdate:mashWater', 15)
    await fire('WaterVolumesCard', 'onMashWaterInput')
    steps.push(snap('mash water typed'))
    await fire('WaterVolumesCard', 'onUpdate:evapRate', 15)
    await fire('WaterVolumesCard', 'onLossInput')
    await fire('WaterVolumesCard', 'onUpdate:spargeWater', 9)
    await fire('WaterVolumesCard', 'onSpargeWaterInput')
    await fire('WaterVolumesCard', 'onUpdate:totalWater', 30)
    await fire('WaterVolumesCard', 'onTotalWaterInput')
    steps.push(snap('water changed'))
    await fire('WaterVolumesCard', 'onReset')
    steps.push(snap('water reset'))

    // Malts.
    const malts = () => props('FermentablesCard').rows as { amount: number }[]
    malts()[0].amount = 5
    await fire('FermentablesCard', 'onAmountInput', 0, box('5'))
    steps.push(snap('malt typed'))
    await fire('FermentablesCard', 'onAmountCommit', 0, box('5'))
    steps.push(snap('malt saved'))
    await fire('FermentablesCard', 'onOrderAmountCommit', 1, box('3'))
    steps.push(snap('malt on-order box'))
    await fire('FermentablesCard', 'onQuickMark', 0)
    steps.push(snap('malt marked'))
    await fire('FermentablesCard', 'onQuickUnmark', 0)
    steps.push(snap('malt unmarked'))
    await fire('FermentablesCard', 'onRemoveOrder', 1)
    steps.push(snap('malt off the list'))
    await fire('FermentablesCard', 'onOrder', 0)
    steps.push(snap('malt order dialog'))
    await fire('FermentableOrderDialog', 'onUpdate:amount', 2.5)
    await fire('FermentableOrderDialog', 'onUpdate:supplierProductId', '501')
    await fire('FermentableOrderDialog', 'onConfirm')
    steps.push(snap('malt ordered'))
    await fire('FermentablesCard', 'onUpdate:rows', [...malts()].reverse())
    steps.push(snap('malt rows replaced'))
    await fire('FermentablesCard', 'onPair', 'Pale Ale Malt', 'fermentable', 501)
    steps.push(snap('malt pairing'))
    await fire('IngredientPairingDialog', 'onLinked', 501, 'Crystal 60 1kg')
    steps.push(snap('linked'))
    await fire('IngredientPairingDialog', 'onUnlinked')
    await fire('IngredientPairingDialog', 'onUpdate:open', false)
    steps.push(snap('unlinked'))

    // Hops.
    await fire('HopsCard', 'onAmountInput', 1, box('50'))
    await fire('HopsCard', 'onAmountCommit', 1, box('50'))
    steps.push(snap('hop saved'))
    await fire('HopsCard', 'onOrder', 1)
    steps.push(snap('hop order dialog'))
    await fire('HopOrderDialog', 'onUpdate:amount', 100)
    await fire('HopOrderDialog', 'onConfirm')
    steps.push(snap('hop ordered'))
    await fire('HopsCard', 'onRemoveOrder', 1)
    await fire('HopsCard', 'onPair', 'Citra', 'hop', null)
    steps.push(snap('hop off the list, pairing'))

    // Miscs and water additions.
    await fire('MiscCard', 'onOrder', 0)
    steps.push(snap('misc order dialog'))
    refuse = new Set(['add'])
    await fire('MiscOrderDialog', 'onConfirm')
    refuse = new Set()
    steps.push(snap('misc order refused'))
    await fire('MiscOrderDialog', 'onUpdate:open', false)
    await fire('BatchWaterAdditionsCard', 'onOrder', 1)
    await fire('MiscOrderDialog', 'onConfirm')
    steps.push(snap('water agent ordered'))
    await fire('BatchWaterAdditionsCard', 'onRemoveOrder', 1)
    await fire('MiscCard', 'onRemoveOrder', 0)
    await fire('MiscCard', 'onPair', 'Irish Moss', 'misc', undefined)
    await fire('MiscCard', 'onRefetch')
    steps.push(snap('misc removals, refetch'))

    // Profiles.
    await fire('BatchMashProfileCard', 'onSelect', 22)
    steps.push(snap('mash picked'))
    await fire('BatchMashProfileCard', 'onRefresh')
    steps.push(snap('mash refreshed'))
    await fire('BatchFermentationProfileCard', 'onSelect', '32')
    steps.push(snap('fermentation picked'))
    await fire('BatchFermentationProfileCard', 'onRefresh')
    steps.push(snap('fermentation refreshed'))

    // Cards that save the batch themselves.
    await fire('WaterProfileCard', 'onUpdateBatch', { water_profile_id: 4 })
    await fire('YeastCard', 'onUpdateBatch', { yeast_pitch: 2 })
    steps.push(snap('water profile and yeast'))

    // Notes.
    const notes = w.get('textarea')
    await notes.setValue('  Mash at 67 instead  ')
    await notes.trigger('blur')
    await flushPromises()
    steps.push(snap('notes saved'))
    await notes.trigger('blur')
    steps.push(snap('notes left again'))

    // A new batch prop: the rows are read again.
    currentBatch = {
      ...structuredClone(BATCH),
      batch_size: 30,
      updated_at: '2026-12-02T10:00:00Z',
      inventory_hops: [...BATCH.inventory_hops, { id: 43, name: 'Saaz', amount: 10, use: 'Boil', time: 15 }],
    }
    await w.setProps({ batch: currentBatch })
    await flushPromises()
    steps.push(snap('new batch prop'))

    // Past planning.
    await w.setProps({ batch: { ...currentBatch, status: 'fermenting' } })
    await flushPromises()
    steps.push(snap('fermenting'))
    await w.findAll('button').find((b) => b.text().includes('Back to'))!.trigger('click')
    steps.push(snap('back to the phase'))
    await w.setProps({ batch: { ...currentBatch, status: 'mystery' } })
    await flushPromises()
    steps.push(snap('unknown status'))

    expect(steps).toMatchSnapshot()
  })

  it('offers a viewer nothing to change, as before', async () => {
    const steps: unknown[] = []
    nuxtGlobals.useState('current-user', () => null).value = { id: 2, role: 'viewer', username: 'viewer' }
    nuxtGlobals.useState('current-user-loaded', () => false).value = true
    const w = await mountPhase({ ...structuredClone(BATCH), status: undefined } as never)
    steps.push(snap('viewer loaded'))
    await fire('FermentablesCard', 'onAmountCommit', 0, box('9'))
    await fire('FermentablesCard', 'onOrderAmountCommit', 1, box('9'))
    await fire('BatchInfoCard', 'onUpdate:targetBatchSize', 40)
    await fire('BatchInfoCard', 'onApplyScaling')
    const notes = w.get('textarea')
    await notes.setValue('viewer notes')
    await notes.trigger('blur')
    await flushPromises()
    steps.push(snap('viewer tried to change things'))
    expect(steps).toMatchSnapshot()
  })

  it('reports a refused save and an empty batch as before', async () => {
    const steps: unknown[] = []
    refuse = new Set(['batch'])
    await mountPhase()
    snap('loaded')
    await fire('HopsCard', 'onAmountCommit', 0, box('25'))
    await fire('BatchInfoCard', 'onUpdate:targetBatchSize', 22)
    await fire('BatchInfoCard', 'onApplyScaling')
    await nextTick()
    steps.push(snap('refused'))
    wrapper?.unmount()
    seen.clear()
    lastProps.clear()
    await mountPhase({ id: 8 } as never)
    steps.push(snap('empty batch'))
    expect(steps).toMatchSnapshot()
  })
})

/**
 * A cider batch on the same phase (docs/beverage-types.md): the cards its
 * definition lists, and what they are handed. Not a snapshot: the cards a
 * cider must not see are named, so adding one to the page fails here.
 */
describe('BatchPlanningPhase for a cider batch', () => {
  const CIDER = {
    id: 7,
    batch_name: 'Dry House Cider #1',
    batch_number: 3,
    batch_size: 20,
    status: 'planning',
    beverage_type: 'cider',
    fermentation_profile_id: 31,
    recipe: { id: 71, name: 'Dry House Cider', style: 'New World Cider', abv: 7.6, og: 1.062, fg: 1.004 },
    inventory_fermentables: [
      { id: 31, name: 'Apple juice, fresh-pressed', amount: 17, amount_is_weight: false, potential: 1.05 },
      { id: 32, name: 'Table sugar', amount: 0.5, amount_is_weight: true, yield_: 100 },
    ],
    inventory_hops: [],
    inventory_miscs: [
      { id: 51, name: 'Yeast nutrient (for juice)', amount: 5, unit: 'g', use: 'Must', type: 'Nutrient' },
      { id: 52, name: 'Malic acid', amount: 3, unit: 'g', type: 'Water Agent' },
    ],
    inventory_yeasts: [{ id: 61, name: 'Cider yeast (M02)' }],
  }
  const CIDER_STYLES = 'GET /beer-styles?limit=1000&beverage_type=cider'

  beforeEach(() => {
    ROUTES[CIDER_STYLES] = [
      { id: 91, name: 'New World Cider', guideline_source_id: 1, abv_min: 5, abv_max: 8, og_min: 1.045, og_max: 1.065, fg_min: 0.995, fg_max: 1.02 },
    ]
  })
  afterEach(() => {
    delete ROUTES[CIDER_STYLES]
  })

  it('shows juice and sugars, additives, yeast and the fermentation profile, and none of the wort cards', async () => {
    await mountPhase(CIDER as never)

    for (const hidden of [
      'BatchEquipmentProfileCard', 'WaterVolumesCard', 'HopsCard', 'WaterProfileCard',
      'BatchWaterAdditionsCard', 'BatchMashProfileCard', 'BatchBoilScheduleCard',
    ] as const) {
      expect(seen.has(hidden), hidden).toBe(false)
    }
    for (const shown of [
      'BatchInfoCard', 'BatchStyleComparisonCard', 'FermentablesCard', 'MiscCard', 'YeastCard',
      'BatchFermentationProfileCard',
    ] as const) {
      expect(seen.has(shown), shown).toBe(true)
    }
    // The schedule slot is still the page's.
    expect(wrapper!.find('.brew-schedule-slot').exists()).toBe(true)
  })

  it('words the header for a must day', async () => {
    await mountPhase(CIDER as never)

    const text = wrapper!.text()
    expect(text).toContain('Finalise the juice, additives, yeast and schedule')
    expect(text).toContain('Start must day')
    expect(text).not.toMatch(/brew day/i)
  })

  it('hands the cards the cider figures and its own rows', async () => {
    await mountPhase(CIDER as never)

    const style = props('BatchStyleComparisonCard')
    expect(style.icon).toBe('mdi:food-apple')
    expect(style.figures).toEqual(['abv', 'og'])
    expect(style['recipe-stats']).toMatchObject({ abv: 7.6, og: 1.062, ibu: 0, color: 0 })

    const juice = props('FermentablesCard')
    expect(juice.must).toBe(true)
    expect(juice.title).toBe('Juice and sugars')
    expect((juice.sources as Array<{ name: string }>).map((row) => row.name)).toEqual([
      'Apple juice, fresh-pressed', 'Table sugar',
    ])
    // Juice is not kept in stock: only the sugar can be missing.
    expect(juice['need-shopping-count']).toBe(1)

    const additives = props('MiscCard')
    expect(additives['beverage-type']).toBe('cider')
    // With no water card, an acid filed as a water agent is listed here.
    expect((additives.miscs as Array<{ name: string }>).map((row) => row.name)).toEqual([
      'Yeast nutrient (for juice)', 'Malic acid',
    ])
  })

  it('asks for the cider styles only', async () => {
    await mountPhase(CIDER as never)

    const asked = log.filter((entry) => Array.isArray(entry) && entry[0] === 'fetch').map((entry) => (entry as string[])[2])
    expect(asked).toContain('/beer-styles?limit=1000&beverage_type=cider')
    expect(asked).not.toContain('/beer-styles?limit=1000')
  })

  it('asks for no mash and no equipment list: it has neither card', async () => {
    await mountPhase(CIDER as never)

    const asked = log.filter((entry) => Array.isArray(entry) && entry[0] === 'fetch').map((entry) => String((entry as string[])[2]))
    expect(asked.filter((url) => url.startsWith('/mash'))).toEqual([])
    expect(asked.filter((url) => url.startsWith('/equipment-profiles'))).toEqual([])
    // The fermentation profiles are still read: that card is a cider's too.
    expect(asked.some((url) => url.includes('fermentation'))).toBe(true)
  })
})
