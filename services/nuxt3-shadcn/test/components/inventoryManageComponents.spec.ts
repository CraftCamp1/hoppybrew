/**
 * Manage Inventory's pieces (#66): the filters pass each value up with a
 * change, the item list hands every row action to the page, and the
 * product picker marks the picked product.
 */
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrency } from '@/composables/useCurrency'

import InventoryItemsFilters from '@/components/inventory/manage/InventoryItemsFilters.vue'
import InventoryItemsTable from '@/components/inventory/manage/InventoryItemsTable.vue'
import InventoryProductPicker from '@/components/inventory/manage/InventoryProductPicker.vue'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import InventoryDashboardStats from '@/components/inventory/manage/InventoryDashboardStats.vue'
import InventoryItemHistoryTable from '@/components/inventory/manage/InventoryItemHistoryTable.vue'
import InventoryTransactionsCard from '@/components/inventory/manage/InventoryTransactionsCard.vue'

// The cost columns go through useCurrency, which asks the app's API for
// exchange rates when it converts (#639): answered here with nothing, so its
// fixed rates apply and no spec reaches the network.
beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 503, json: async () => ({}) })))
  localStorage.removeItem('displayCurrency')
  useCurrency().setDisplayCurrency('EUR')
})
afterEach(() => vi.unstubAllGlobals())

const global = { stubs: { Icon: true, NuxtLink: { template: '<a><slot /></a>' } } }

const ITEM = {
  id: 4,
  name: 'Cascade',
  category: 'hop',
  subcategory: 'Pellet',
  default_unit: 'g',
  is_active: true,
  created_at: '',
  updated_at: '',
  current_stock: 50,
  current_stock_unit: 'g',
  reorder_point: 100,
  is_low_stock: true,
  storage_location: 'Freezer',
}

describe('InventoryItemsFilters', () => {
  // The order of the two events depends on the Input's (asynchronous) model
  // update, which jsdom and a browser schedule differently; only that both
  // arrive is pinned here.
  it('passes the search up with a search, and "low only" with a change', async () => {
    const wrapper = mount(InventoryItemsFilters, {
      props: { search: '', category: 'all', lowStockOnly: false },
      global,
    })
    await wrapper.get('input[placeholder="Search items..."]').setValue('cas')
    expect(wrapper.emitted('update:search')).toEqual([['cas']])
    // A keystroke is `search`, which the page debounces (#538), not `change`,
    // which reloads at once.
    expect(wrapper.emitted('search')).toHaveLength(1)
    expect(wrapper.emitted('change')).toBeUndefined()
    await wrapper.get('#low-stock').setValue(true)
    expect(wrapper.emitted('update:lowStockOnly')).toEqual([[true]])
    expect(wrapper.emitted('change')).toHaveLength(1)
    // The label names the box (#499).
    expect(wrapper.get('label[for="low-stock"]').text()).toBe('Low inventory only')
  })
})

describe('InventoryItemsTable', () => {
  it('offers to add the first item when there is none', async () => {
    const wrapper = mount(InventoryItemsTable, { props: { items: [] }, global })
    expect(wrapper.text()).toContain('No inventory items')
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('add-item')).toHaveLength(1)
  })

  it('marks a low row and hands each action to the page', async () => {
    const wrapper = mount(InventoryItemsTable, { props: { items: [ITEM as any] }, global })
    const row = wrapper.findAll('tr')[1]
    expect(row.classes()).toContain('bg-red-50')
    expect(row.text()).toContain('Reorder at 100 g')
    expect(row.text()).toContain('Freezer')
    for (const [title, event] of [
      ['Purchase', 'purchase'],
      ['Use', 'use'],
      ['Adjust', 'adjust'],
      ['View History', 'history'],
      ['Delete', 'delete'],
    ]) {
      await row.get(`button[title="${title}"]`).trigger('click')
      expect(wrapper.emitted(event)?.[0], event).toEqual([ITEM])
    }
  })
})

describe('InventoryProductPicker', () => {
  const suppliers = [{ id: 3, name: 'BrewShop' } as any]
  const results = [
    { id: 21, name: 'Cascade 100 g', supplier_id: 3, price: 4.2, currency: 'EUR', package_size: '100 g' },
    { id: 22, name: 'Cascade 1 kg', supplier_id: 9, price: null },
  ] as any[]

  it('lists the results with their supplier and marks the picked one', async () => {
    const wrapper = mount(InventoryProductPicker, {
      props: { query: 'cas', supplier: 'all', suppliers, results, loading: false, error: null, selected: results[0] },
      global,
    })
    const buttons = wrapper.findAll('.max-h-60 button')
    expect(buttons[0].text()).toContain('BrewShop')
    expect(buttons[0].text()).toContain('4.2 EUR')
    expect(buttons[0].classes()).toContain('bg-accent')
    expect(buttons[1].text()).toContain('Unknown supplier')
    expect(buttons[1].text()).toContain('—')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('select')?.[0]).toEqual([results[1]])
    expect(wrapper.text()).toContain('After creating the inventory item')
  })

  it('says when nothing matched, but only from two characters', () => {
    const props = { supplier: 'all' as const, suppliers, results: [] as SupplierProduct[], loading: false, error: null as string | null, selected: null as SupplierProduct | null }
    expect(mount(InventoryProductPicker, { props: { ...props, query: 'c' }, global }).text()).not.toContain('No results.')
    expect(mount(InventoryProductPicker, { props: { ...props, query: 'ca' }, global }).text()).toContain('No results.')
    expect(
      mount(InventoryProductPicker, { props: { ...props, query: 'ca', error: 'Failed to search products' }, global }).text()
    ).toContain('Failed to search products')
  })
})

describe('InventoryDashboardStats', () => {
  it('outlines the low and expiring cards only when there is something', () => {
    const quiet = mount(InventoryDashboardStats, { props: { dashboard: null }, global })
    expect(quiet.html()).not.toContain('border-red-500')
    const busy = mount(InventoryDashboardStats, {
      props: { dashboard: { total_items: 3, total_value: 12.5, low_stock_count: 1, expiring_soon_count: 2 } as any },
      global,
    })
    expect(busy.html()).toContain('border-red-500')
    expect(busy.html()).toContain('border-yellow-500')
    expect(busy.text()).toContain('€12.50')
  })
})

describe('the cost columns (#538)', () => {
  const TX = {
    id: 1,
    stock_item_id: 4,
    stock_item_name: 'Cascade',
    transaction_type: 'purchase',
    quantity: 100,
    unit: 'g',
    transaction_date: '2026-12-10T10:00:00Z',
    created_at: '2026-12-10T10:00:00Z',
  }

  it('shows a cost of 0 as a price, and only a missing one as "–"', () => {
    const free = mount(InventoryItemsTable, { props: { items: [{ ...ITEM, average_cost: 0 }] }, global })
    expect(free.text()).toContain('€0.00')
    const unpriced = mount(InventoryItemsTable, { props: { items: [ITEM] }, global })
    expect(unpriced.text()).not.toContain('€')

    const zero = mount(InventoryDashboardStats, {
      props: { dashboard: { total_items: 1, total_value: 0, low_stock_count: 0, expiring_soon_count: 0 } as any },
      global,
    })
    expect(zero.text()).toContain('€0.00')

    const history = mount(InventoryItemHistoryTable, {
      props: { transactions: [{ ...TX, total_cost: 0, currency: 'EUR' }] as any },
      global,
    })
    expect(history.text()).toContain('€0.00')
  })

  it('takes a transaction as bought in its own currency, not always EUR', () => {
    const { setDisplayCurrency, convertCurrency } = useCurrency()
    const props = { transactions: [{ ...TX, total_cost: 250, currency: 'CZK' }] as any }

    // Shown in the app's currency: 250 CZK is not 250 EUR.
    const inEur = mount(InventoryTransactionsCard, { props, global })
    expect(inEur.text()).not.toContain('€250')
    expect(inEur.text()).toContain(
      new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR' }).format(
        convertCurrency(250, 'CZK', 'EUR')
      )
    )

    setDisplayCurrency('CZK')
    const inCzk = mount(InventoryTransactionsCard, { props, global })
    expect(inCzk.text()).toContain(
      new Intl.NumberFormat('en-US', { style: 'currency', currency: 'CZK' }).format(250)
    )
  })

  it("converts to the currency picked for the app, as the products page does", () => {
    const { setDisplayCurrency, convertCurrency } = useCurrency()
    setDisplayCurrency('DKK')
    const dkk = (eur: number) =>
      new Intl.NumberFormat('en-US', {
        style: 'currency', currency: 'DKK', minimumFractionDigits: 2, maximumFractionDigits: 2,
      }).format(convertCurrency(eur, 'EUR', 'DKK'))

    const stats = mount(InventoryDashboardStats, {
      props: { dashboard: { total_items: 1, total_value: 10, low_stock_count: 0, expiring_soon_count: 0 } as any },
      global,
    })
    expect(stats.text()).toContain(dkk(10))

    const items = mount(InventoryItemsTable, { props: { items: [{ ...ITEM, average_cost: 0 }] }, global })
    expect(items.text()).toContain(dkk(0))
  })
})

describe('InventoryTransactionsCard', () => {
  it('says why the history could not be loaded', () => {
    const wrapper = mount(InventoryTransactionsCard, {
      props: { transactions: [], error: 'Server down' },
      global,
    })
    expect(wrapper.get('[role="alert"]').text()).toBe('Server down')
  })
})
