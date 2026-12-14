/**
 * The last list pages on the shared scaffold (#122): the shopping list, the
 * orders, the equipment profiles and the water profiles.
 *
 * Each keeps its own data, filters, actions and result markup; what is pinned
 * here is the shared part (header, count, toolbar, the loading / error /
 * empty / no-match states) plus the behaviour each page had and must keep.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, reactive, ref, type Component, type Ref } from 'vue'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { WantedItem } from '@/composables/useInventoryLedger'
import { useViewMode } from '@/composables/useViewMode'
import type { EquipmentProfileRow } from '@/composables/equipmentProfilePage'
import type { WaterProfileRow } from '@/composables/waterProfilePage'

import ShoppingListPage from '@/pages/inventory/shopping-list/index.vue'
import OrdersPage from '@/pages/inventory/orders/index.vue'
import EquipmentPage from '@/pages/profiles/equipment/index.vue'
import WaterPage from '@/pages/profiles/water.vue'

// vi.mock is hoisted above the imports: the two pages get these.
const equipmentPage = vi.hoisted(() => ({ current: null as unknown }))
vi.mock('@/composables/useEquipmentProfilesPage', () => ({
  useEquipmentProfilesPage: () => equipmentPage.current,
}))
const waterPage = vi.hoisted(() => ({ current: null as unknown }))
vi.mock('@/composables/useWaterProfilesPage', () => ({
  useWaterProfilesPage: () => waterPage.current,
}))


// Nuxt's component auto-import, by hand.
const components = {
  Alert, AlertDescription, AlertTitle, Badge, Button,
  Card, CardContent, CardDescription, CardHeader, CardTitle,
  Tabs, TabsList, TabsTrigger,
}
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to', 'href'], template: '<a :href="to || href"><slot /></a>' },
  EquipmentProfileCard: {
    props: ['equipmentItem'],
    template: '<div class="equipment-card">{{ equipmentItem.name }}</div>',
  },
  EquipmentNewProfileDialog: {
    props: ['open'],
    emits: ['update:open'],
    template: '<button data-testid="new-equipment" :data-open="open" @click="$emit(\'update:open\', true)">New Profile</button>',
  },
  EquipmentEditDialog: true,
  EquipmentDeleteDialog: true,
  WaterProfileFormDialog: true,
  WaterProfileViewDialog: true,
  ShoppingListAddDialog: { props: ['open'], template: '<div data-testid="add-dialog" :data-open="open" />' },
  ShoppingListOrderDialog: true,
  ShoppingListShipDialog: true,
  ShoppingListReceiveDialog: true,
  ShoppingListBulkOrderDialog: true,
}

let wrapper: VueWrapper | null = null
async function open(page: Component) {
  wrapper = mount(page, { global: { components, stubs } })
  await flushPromises()
  await flushPromises()
  return wrapper
}
const has = (w: VueWrapper, id: string) => w.find(`[data-testid="${id}"]`).exists()
const button = (w: VueWrapper, text: string) => {
  const found = w.findAll('button').find((b) => b.text().trim() === text)
  if (!found) throw new Error(`no button "${text}" in: ${w.findAll('button').map((b) => b.text()).join(' | ')}`)
  return found
}

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  localStorage.clear()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('confirm', () => true)
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([]),
    products: ref([]),
    fetchSuppliers: vi.fn(async () => []),
    fetchProducts: vi.fn(async () => []),
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
})

const wanted = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  custom_name: 'Pale Ale Malt',
  quantity: 25,
  unit: 'kg',
  priority: 'normal',
  status: 'wanted',
  created_at: '',
  updated_at: '',
  ...over,
})

// ---------------------------------------------------------------- shopping list

describe('/inventory/shopping-list', () => {
  let fetchWantedItems: ReturnType<typeof vi.fn>
  function ledgerWith(items: WantedItem[] | Error) {
    fetchWantedItems = vi.fn(async () => {
      if (items instanceof Error) throw items
      return items
    })
    vi.stubGlobal('useInventoryLedger', () => ({ fetchWantedItems }))
  }
  const ITEMS = [
    wanted({ id: 1, custom_name: 'Star San', status: 'wanted' }),
    wanted({ id: 2, custom_name: 'Irish Moss', status: 'ordered', order_reference: 'ORD-1', order_cost: 3.2 }),
    wanted({ id: 3, custom_name: 'Gypsum', status: 'shipped', estimated_cost: 2 }),
  ]

  it('has the shared header, its links and Add Item', async () => {
    ledgerWith(ITEMS)
    const page = await open(ShoppingListPage)

    expect(has(page, 'list-page')).toBe(true)
    expect(page.get('h1').text()).toBe('Shopping List')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('3 items')
    const actions = page.get('[data-testid="list-page-actions"]').text()
    for (const label of ['Orders', 'Product Catalog', 'Inventory', 'Add Item']) expect(actions).toContain(label)
  })

  it('searches in the shared toolbar and offers to clear a search that hides everything', async () => {
    ledgerWith(ITEMS)
    const page = await open(ShoppingListPage)

    await page.get('[data-testid="list-search"]').setValue('moss')
    expect(page.text()).toContain('Irish Moss')
    expect(page.text()).not.toContain('Star San')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('1 item')

    await page.get('[data-testid="list-search"]').setValue('nothing like this')
    expect(page.get('[data-testid="list-no-matches"]').text()).toContain('No items match your search or filters')
    await page.get('[data-testid="list-clear-filters"]').trigger('click')
    await flushPromises()
    expect(has(page, 'list-no-matches')).toBe(false)
    expect((page.get('[data-testid="list-search"]').element as HTMLInputElement).value).toBe('')
    expect(page.text()).toContain('Star San')
  })

  it('says the list is empty, with Add First Item for a brewer', async () => {
    ledgerWith([])
    const page = await open(ShoppingListPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No items in shopping list')
    expect(page.get('[data-testid="list-empty"]').text()).toContain('Add items you need to purchase')
    await button(page, 'Add First Item').trigger('click')
    expect(page.get('[data-testid="add-dialog"]').attributes('data-open')).toBe('true')
  })

  it('offers a viewer no Add Item and no Add First Item', async () => {
    useState<unknown>('current-user', () => null).value = { id: 2, username: 'v', role: 'viewer', full_name: 'V' }
    ledgerWith([])
    const page = await open(ShoppingListPage)

    expect(has(page, 'shopping-list-read-only')).toBe(true)
    expect(page.get('[data-testid="list-empty"]').text()).toContain('Nothing is wanted or on order right now')
    expect(page.text()).not.toContain('Add First Item')
    expect(page.get('[data-testid="list-page-actions"]').text()).not.toContain('Add Item')
  })

  it('filters by a total tile, which is a button and shows it is on', async () => {
    ledgerWith(ITEMS)
    const page = await open(ShoppingListPage)

    const tiles = page.findAll('[data-testid="list-total"]')
    expect(tiles.map((t) => t.element.tagName)).toEqual(['BUTTON', 'BUTTON', 'DIV'])
    expect(tiles[0].attributes('aria-pressed')).toBe('false')
    await tiles[0].trigger('click')
    await flushPromises()
    expect(fetchWantedItems).toHaveBeenCalledTimes(2)
    expect(page.findAll('[data-testid="list-total"]')[0].attributes('aria-pressed')).toBe('true')
    expect(page.text()).toContain('Star San')
    expect(page.text()).not.toContain('Gypsum')
  })

  it('shows a failed load in the shared error state, without the totals', async () => {
    ledgerWith(new Error('Failed to load shopping list'))
    const page = await open(ShoppingListPage)

    expect(page.get('[data-testid="list-error"]').text()).toContain('Failed to load shopping list')
    expect(has(page, 'list-total')).toBe(false)
  })

  it('switches table and cards with the shared, named view toggle', async () => {
    ledgerWith(ITEMS)
    const page = await open(ShoppingListPage)

    const cards = page.get('[data-testid="list-view-cards"]')
    expect(cards.attributes('aria-label')).toBe('Card view')
    await cards.trigger('click')
    expect(page.get('[data-testid="list-view-cards"]').attributes('aria-pressed')).toBe('true')
    expect(page.get('[data-testid="list-view-table"]').attributes('aria-pressed')).toBe('false')
  })
})

// ----------------------------------------------------------------------- orders

describe('/inventory/orders', () => {
  function ordersWith(items: WantedItem[] | Error) {
    vi.stubGlobal('useInventoryLedger', () => ({
      fetchOrderItems: vi.fn(async () => {
        if (items instanceof Error) throw items
        return items
      }),
    }))
  }
  const ORDERED = [
    wanted({ id: 1, status: 'ordered', order_reference: 'ORD-1', order_cost: 40, ordered_at: '2026-12-01T10:00:00Z' }),
    wanted({ id: 2, custom_name: 'Cascade', status: 'received', order_reference: 'ORD-2', order_cost: 10, ordered_at: '2026-11-01T10:00:00Z' }),
  ]

  it('has the shared header with the count and the Shopping List link', async () => {
    ordersWith(ORDERED)
    const page = await open(OrdersPage)

    expect(has(page, 'list-page')).toBe(true)
    expect(page.get('h1').text()).toBe('Orders')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 orders')
    expect(page.get('[data-testid="list-page-actions"]').text()).toContain('Shopping List')
  })

  it('keeps the three totals, with and without VAT', async () => {
    ordersWith(ORDERED)
    const page = await open(OrdersPage)

    const tiles = page.findAll('[data-testid="list-total"]')
    expect(tiles.map((t) => t.find('[data-testid="list-total-count"]').text())).toEqual(['1', '1', '2'])
    // Intl puts a no-break space before the euro sign.
    const plain = (text: string) => text.replace(/\s/g, ' ')
    expect(tiles.map((t) => plain(t.get('[data-testid="list-total-value"]').text()))).toEqual(['48,00 €', '12,00 €', '60,00 €'])
    expect(plain(tiles[0].text())).toContain('excl. VAT: 40,00 €')
    expect(plain(tiles[2].text())).toContain('VAT 20%: 10,00 €')
  })

  it('says there are no orders yet, with the way to the shopping list', async () => {
    ordersWith([])
    const page = await open(OrdersPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No orders yet')
    expect(page.get('[data-testid="list-empty"]').text()).toContain('Go to Shopping List')
    expect(has(page, 'list-total')).toBe(false)
  })

  it('shows a failed load as an error, not as "No orders yet"', async () => {
    ordersWith(new Error('Failed to load orders'))
    const page = await open(OrdersPage)

    expect(page.get('[data-testid="list-error"]').text()).toContain('Failed to load orders')
    expect(page.text()).not.toContain('No orders yet')
  })
})

// ------------------------------------------------------------ equipment profiles

const kettle = (over: Partial<EquipmentProfileRow> = {}) =>
  ({ id: 1, name: 'Kettle 70', ...over }) as EquipmentProfileRow

function equipmentState(over: Record<string, unknown> = {}) {
  const state = {
    equipment: ref<EquipmentProfileRow[]>([kettle(), kettle({ id: 2, name: 'All-in-one 30' })]),
    selectedEquipment: ref(null),
    editDialogOpen: ref(false),
    deleteDialogOpen: ref(false),
    loading: ref(false),
    error: ref<string | null>(null),
    formError: ref<string | null>(null),
    actionError: ref<string | null>(null),
    newEquipmentDialog: ref(false),
    newEquipment: reactive({}),
    fetchEquipment: vi.fn(),
    createEquipment: vi.fn(),
    updateEquipment: vi.fn(),
    deleteEquipment: vi.fn(),
    duplicateEquipment: vi.fn(),
    openEditDialog: vi.fn(),
    openDeleteDialog: vi.fn(),
  }
  for (const [k, v] of Object.entries(over)) (state as unknown as Record<string, Ref<unknown>>)[k].value = v
  equipmentPage.current = state
  return state
}

describe('/profiles/equipment', () => {
  it('has the shared header with the count and New Profile', async () => {
    equipmentState()
    const page = await open(EquipmentPage)

    expect(has(page, 'list-page')).toBe(true)
    expect(page.get('h1').text()).toBe('Equipment Profiles')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 profiles')
    expect(page.get('[data-testid="list-page-actions"]').find('[data-testid="new-equipment"]').exists()).toBe(true)
    expect(page.findAll('.equipment-card').map((c) => c.text())).toEqual(['Kettle 70', 'All-in-one 30'])
  })

  it('shows only the empty state for no profiles, and Create First Profile opens the dialog', async () => {
    const state = equipmentState({ equipment: [] })
    const page = await open(EquipmentPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No equipment profiles')
    expect(page.find('.grid').exists()).toBe(false)
    await button(page, 'Create First Profile').trigger('click')
    expect(state.newEquipmentDialog.value).toBe(true)
  })

  it('shows a failed load in the shared error state, with Try Again', async () => {
    const state = equipmentState({ error: 'Failed to load equipment profiles' })
    const page = await open(EquipmentPage)

    const error = page.get('[data-testid="list-error"]')
    expect(error.text()).toContain('Failed to load equipment profiles')
    await error.get('button').trigger('click')
    expect(state.fetchEquipment).toHaveBeenCalledTimes(1)
    expect(page.find('.equipment-card').exists()).toBe(false)
  })

  it('says a refused duplicate above the list, which stays (#626)', async () => {
    equipmentState({ actionError: 'Name already taken' })
    const page = await open(EquipmentPage)

    expect(page.get('[data-testid="action-error"]').text()).toBe('Name already taken')
    expect(page.findAll('.equipment-card')).toHaveLength(2)
  })

  it('shows the loading state, announced', async () => {
    equipmentState({ loading: true })
    const page = await open(EquipmentPage)

    expect(page.get('[data-testid="list-loading"]').attributes('role')).toBe('status')
    expect(page.find('.equipment-card').exists()).toBe(false)
  })
})

// ---------------------------------------------------------------- water profiles

const water = (over: Partial<WaterProfileRow>) =>
  ({
    id: 1, name: 'Tap', profile_type: 'source', calcium: 50, magnesium: 10, sodium: 15,
    chloride: 40, sulfate: 60, bicarbonate: 120, is_default: false, ...over,
  }) as WaterProfileRow

function waterState(profiles: WaterProfileRow[], over: Record<string, unknown> = {}) {
  const all = ref(profiles)
  const filterType = ref<'source' | 'target' | null>(null)
  const state = {
    profiles: all,
    loading: ref(false),
    error: ref<string | null>(null),
    formError: ref<string | null>(null),
    actionError: ref<string | null>(null),
    dialogOpen: ref(false),
    viewDialogOpen: ref(false),
    saving: ref(false),
    isEditing: ref(false),
    selectedProfile: ref(null),
    filterType,
    filteredProfiles: computed(() =>
      filterType.value ? all.value.filter((p) => p.profile_type === filterType.value) : all.value
    ),
    styleTargets: ref({}),
    selectedStyleKey: ref(''),
    selectedTarget: ref(null),
    formData: reactive({}),
    openCreateDialog: vi.fn(),
    viewProfile: vi.fn(),
    editProfile: vi.fn(),
    applyProfile: vi.fn(),
    saveProfile: vi.fn(),
    deleteProfile: vi.fn(),
  }
  for (const [k, v] of Object.entries(over)) (state as unknown as Record<string, Ref<unknown>>)[k].value = v
  waterPage.current = state
  return state
}

const TAP = water({ id: 1, name: 'Tap', profile_type: 'source' })
const BURTON = water({ id: 2, name: 'Burton', profile_type: 'target' })
const rows = (w: VueWrapper) => w.findAll('tbody tr').map((r) => r.find('td').text())

describe('/profiles/water', () => {
  it('has the shared header with the count and New Profile', async () => {
    const state = waterState([TAP, BURTON])
    const page = await open(WaterPage)

    expect(has(page, 'list-page')).toBe(true)
    expect(page.get('h1').text()).toBe('Water Profiles')
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('2 of 2 profiles')
    await button(page, 'New Profile').trigger('click')
    expect(state.openCreateDialog).toHaveBeenCalledTimes(1)
    expect(rows(page)).toEqual(['Tap', 'Burton'])
  })

  it('filters by the type tabs, as before', async () => {
    const state = waterState([TAP, BURTON])
    const page = await open(WaterPage)

    const tab = (name: string) => page.findAll('[role="tab"]').find((t) => t.text() === name)!
    await tab('Target Profiles').trigger('mousedown', { button: 0 })
    await tab('Target Profiles').trigger('click')
    await flushPromises()
    expect(state.filterType.value).toBe('target')
    expect(rows(page)).toEqual(['Burton'])
    expect(page.get('[data-testid="list-page-count"]').text()).toBe('1 of 2 profiles')

    await tab('All Profiles').trigger('mousedown', { button: 0 })
    await tab('All Profiles').trigger('click')
    await flushPromises()
    expect(state.filterType.value).toBe(null)
    expect(rows(page)).toEqual(['Tap', 'Burton'])
  })

  it('offers to clear a tab with nothing in it, and goes back to All Profiles', async () => {
    const state = waterState([TAP])
    state.filterType.value = 'target'
    const page = await open(WaterPage)

    expect(page.get('[data-testid="list-no-matches"]').text()).toContain('No water profiles match')
    await page.get('[data-testid="list-clear-filters"]').trigger('click')
    await flushPromises()
    expect(state.filterType.value).toBe(null)
    const selected = page.findAll('[role="tab"]').find((t) => t.attributes('aria-selected') === 'true')!
    expect(selected.text()).toBe('All Profiles')
    expect(rows(page)).toEqual(['Tap'])
  })

  it('shows an empty state for no profiles, with Create First Profile', async () => {
    const state = waterState([])
    const page = await open(WaterPage)

    expect(page.get('[data-testid="list-empty"]').text()).toContain('No water profiles yet')
    await button(page, 'Create First Profile').trigger('click')
    expect(state.openCreateDialog).toHaveBeenCalledTimes(1)
  })

  it('shows a failed load in the shared error state', async () => {
    waterState([], { error: 'Failed to load water profiles' })
    const page = await open(WaterPage)

    expect(page.get('[data-testid="list-error"]').text()).toContain('Failed to load water profiles')
    expect(has(page, 'list-empty')).toBe(false)
  })

  it('says a refused delete above the table, which stays (#626)', async () => {
    waterState([TAP, BURTON], { actionError: 'In use by a recipe' })
    const page = await open(WaterPage)

    expect(page.get('[data-testid="action-error"]').text()).toBe('In use by a recipe')
    expect(rows(page)).toEqual(['Tap', 'Burton'])
  })
})
