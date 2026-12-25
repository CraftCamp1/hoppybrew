/**
 * Manage Inventory's plain helpers (#66): moved out of
 * pages/inventory/manage.vue unchanged, pinned here on their own.
 */
import { describe, expect, it, vi } from 'vitest'
import { setLanguage } from '@/lib/translate'

import { calendarDay } from '@/composables/calendarDay'
import {
  adjustFormFor,
  expiresSoon,
  filterStockItems,
  formatStockCurrency,
  formatStockDate,
  formatStockQuantity,
  INVENTORY_CATEGORIES,
  INVENTORY_UNITS,
  normalizeCategoryParam,
  purchaseFormFor,
  purchaseFormForNewItem,
  TRANSACTION_TYPES,
  usageFormFor,
  emptyPurchaseForm,
  emptyUsageForm,
} from '@/composables/inventoryManage'
import type { StockItem } from '~/composables/useInventoryLedger'

const item = (over: Partial<StockItem> = {}): StockItem => ({
  id: 4,
  name: 'Cascade',
  category: 'hop',
  subcategory: 'Pellet',
  default_unit: 'g',
  is_active: true,
  created_at: '',
  updated_at: '',
  ...over,
})

describe('the lists', () => {
  it('keeps the categories, units and transaction types the page showed', () => {
    expect(INVENTORY_CATEGORIES.map((c) => c.value)).toEqual([
      'fermentable', 'hop', 'yeast', 'misc', 'equipment', 'consumable', 'other',
    ])
    expect(INVENTORY_UNITS).toEqual(['g', 'kg', 'oz', 'lb', 'ml', 'L', 'pcs', 'pkg'])
    expect(TRANSACTION_TYPES.use).toEqual({ label: 'Used', color: 'text-neutral', icon: 'lucide:minus' })
    expect(Object.keys(TRANSACTION_TYPES)).toHaveLength(11)
  })
})

describe('?category=', () => {
  it('reads the old per-ingredient spellings', () => {
    expect(normalizeCategoryParam('Malts')).toBe('fermentable')
    expect(normalizeCategoryParam(' hops ')).toBe('hop')
    expect(normalizeCategoryParam(['yeasts', 'x'])).toBe('yeast')
    expect(normalizeCategoryParam('miscs')).toBe('misc')
    expect(normalizeCategoryParam('equipment')).toBe('equipment')
    expect(normalizeCategoryParam('')).toBeNull()
    expect(normalizeCategoryParam(undefined)).toBeNull()
  })
})

describe('the item search', () => {
  const items = [
    item({ id: 1, name: 'Pilsner Malt', category: 'fermentable', subcategory: undefined }),
    item({ id: 2, name: 'Cascade', storage_location: 'Freezer' }),
    item({ id: 3, name: 'US-05', category: 'yeast', subcategory: 'Dry' }),
  ]

  it('matches the name, category, subcategory or location, ignoring case', () => {
    expect(filterStockItems(items, '').map((i) => i.id)).toEqual([1, 2, 3])
    expect(filterStockItems(items, 'MALT').map((i) => i.id)).toEqual([1])
    expect(filterStockItems(items, 'yeast').map((i) => i.id)).toEqual([3])
    expect(filterStockItems(items, 'dry').map((i) => i.id)).toEqual([3])
    expect(filterStockItems(items, 'freez').map((i) => i.id)).toEqual([2])
  })

  it('returns a copy', () => {
    expect(filterStockItems(items, '')).not.toBe(items)
  })
})

describe('formatting', () => {
  it('uses the selected decimal separator for stock quantities', ({ onTestFinished }) => {
    onTestFinished(() => setLanguage('en'))
    setLanguage('cs')
    expect(formatStockQuantity(1.5, 'kg')).toBe('1,5 kg')
  })

  it('prints a dash for what is missing', () => {
    expect(formatStockQuantity(undefined, 'g')).toBe('–')
    expect(formatStockQuantity(0, 'g')).toBe('0 g')
    expect(formatStockQuantity(1500)).toBe(`${(1500).toLocaleString()} `)
    expect(formatStockCurrency(undefined)).toBe('–')
    expect(formatStockCurrency(null)).toBe('–')
    expect(formatStockCurrency(12.5)).toBe('€12.50')
    expect(formatStockDate(undefined)).toBe('–')
  })

  it('shows a cost of 0 as a price, not as "–" (#538)', () => {
    expect(formatStockCurrency(0)).toBe('€0.00')
    expect(formatStockCurrency('0.00')).toBe('€0.00')
  })

  it("shows a cost in its own currency, through the app's formatter (#538)", () => {
    expect(formatStockCurrency(12.5, 'CZK')).toBe(
      new Intl.NumberFormat('en-US', { style: 'currency', currency: 'CZK' }).format(12.5)
    )
    // The formatter is `useCurrency().formatPrice`: it is handed the amount
    // and the currency it was recorded in, EUR when the row names none.
    const formatPrice = vi.fn((price?: number | null, currency?: string) => `${price} ${currency} in DKK`)
    expect(formatStockCurrency(0, null, formatPrice)).toBe('0 EUR in DKK')
    expect(formatStockCurrency(4, 'CZK', formatPrice)).toBe('4 CZK in DKK')
    expect(formatStockCurrency(undefined, 'CZK', formatPrice)).toBe('–')
  })

  it('calls an expiry within 30 days soon', () => {
    const now = Date.parse('2026-12-10T12:00:00Z')
    expect(expiresSoon('2026-12-20', now)).toBe(true)
    expect(expiresSoon('2027-02-01', now)).toBe(false)
  })
})

describe('the forms', () => {
  it('starts a purchase from the reorder quantity and the average cost', () => {
    expect(
      purchaseFormFor(item({ reorder_quantity: 500, average_cost: 0.05, supplier_name: 'BrewShop', preferred_supplier_id: 3 }))
    ).toEqual({
      stock_item_id: 4,
      quantity: 500,
      unit: 'g',
      unit_cost: 0.05,
      currency: 'EUR',
      supplier_id: 3,
      supplier_name: 'BrewShop',
      lot_number: '',
      expiry_date: '',
      manufacture_date: '',
      order_reference: '',
      transaction_date: calendarDay(new Date()),
      notes: '',
    })
    expect(purchaseFormFor(item()).quantity).toBe(1000)
  })

  it("starts a new item's purchase empty, with its supplier's name and currency", () => {
    const suppliers = [{ id: 3, name: 'BrewShop', currency: 'CZK' }]
    const form = purchaseFormForNewItem(item({ preferred_supplier_id: 3 }), emptyPurchaseForm(), suppliers)
    expect(form).toMatchObject({
      stock_item_id: 4,
      quantity: 0,
      unit_cost: 0,
      supplier_id: 3,
      supplier_name: 'BrewShop',
      currency: 'CZK',
    })
    const unknown = purchaseFormForNewItem(item({ preferred_supplier_id: 9, default_unit: '' }), emptyPurchaseForm(), suppliers)
    expect(unknown).toMatchObject({ supplier_name: '', currency: 'EUR', unit: 'g' })
  })

  it('starts a use at zero, with no batch, and an adjustment at what is on hand', () => {
    // No batch, not batch 0: 0 was sent and answered "Batch not found" (#538).
    expect(usageFormFor(item())).toEqual({
      stock_item_id: 4, batch_id: null, quantity: 0, unit: 'g', lot_number: '', notes: '',
    })
    expect(emptyUsageForm().batch_id).toBeNull()
    expect(adjustFormFor(item({ current_stock: 120, current_stock_unit: 'kg', storage_location: 'Shelf' }))).toEqual({
      stock_item_id: 4, new_quantity: 120, unit: 'kg', reason: '', location: 'Shelf', notes: '',
    })
    expect(adjustFormFor(item())).toMatchObject({ new_quantity: 0, unit: 'g', location: '' })
  })
})
