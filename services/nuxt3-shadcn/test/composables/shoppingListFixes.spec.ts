/**
 * The plain rules behind the shopping-list fixes of #581: Add Item's
 * categories, the Status filter, the supplier Select's value, a bulk order's
 * outcome and the order header's total.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import type { WantedItem } from '@/composables/useInventoryLedger'
import {
  SHOPPING_LIST_CATEGORIES,
  apiStatusFor,
  bulkOrderOutcome,
  filterWantedItemsByStatus,
  itemsMarkedOrdered,
  newWantedItemBody,
  emptyNewWantedItem,
  orderTotalIncVat,
  supplierIdFromSelect,
  supplierSelectValue,
} from '@/composables/shoppingList'

const item = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  quantity: 1,
  priority: 'normal',
  status: 'wanted',
  created_at: '',
  updated_at: '',
  ...over,
})

describe('Add Item categories', () => {
  // The API's `ItemCategory`, read from the backend schema itself so the two
  // cannot drift apart again.
  const schema = readFileSync(
    resolve(__dirname, '../../../backend/Database/Schemas/stock_ledger.py'),
    'utf8'
  )
  const literal = schema.match(/ItemCategory = Literal\[([^\]]*)\]/)?.[1] ?? ''
  const apiCategories = [...literal.matchAll(/"([^"]+)"/g)].map((m) => m[1])

  it('are exactly the values the API accepts', () => {
    expect(apiCategories).toContain('fermentable')
    expect(SHOPPING_LIST_CATEGORIES.map((c) => c.value).sort()).toEqual([...apiCategories].sort())
  })

  it('keep their plural labels', () => {
    const labels = Object.fromEntries(SHOPPING_LIST_CATEGORIES.map((c) => [c.value, c.label]))
    expect(labels).toMatchObject({ fermentable: 'Fermentables', hop: 'Hops', consumable: 'Consumables' })
  })

  it('go out in the Add Item body as the API spells them', () => {
    const body = newWantedItemBody({ ...emptyNewWantedItem(), custom_name: 'Cascade', category: 'hop' })
    expect(body.category).toBe('hop')
  })
})

describe('the Status filter', () => {
  const items = [
    item({ id: 1, status: 'wanted' }),
    item({ id: 2, status: 'ordered' }),
    item({ id: 3, status: 'shipped' }),
  ]

  it('asks the API only for what its list leaves out', () => {
    expect(apiStatusFor('all')).toBeUndefined()
    expect(apiStatusFor('wanted')).toBeUndefined()
    expect(apiStatusFor('in_progress')).toBeUndefined()
    expect(apiStatusFor('ordered')).toBeUndefined()
    expect(apiStatusFor('received')).toBe('received')
    expect(apiStatusFor('cancelled')).toBe('cancelled')
  })

  it('keeps ordered and shipped together for Ordered / Shipped', () => {
    expect(filterWantedItemsByStatus(items, 'in_progress').map((i) => i.id)).toEqual([2, 3])
    expect(filterWantedItemsByStatus(items, 'wanted').map((i) => i.id)).toEqual([1])
    expect(filterWantedItemsByStatus(items, 'shipped').map((i) => i.id)).toEqual([3])
    expect(filterWantedItemsByStatus(items, 'all')).toHaveLength(3)
  })
})

describe('the supplier Select value', () => {
  it('is the id as a string, and empty for no supplier so the placeholder shows', () => {
    expect(supplierSelectValue(2)).toBe('2')
    expect(supplierSelectValue(0)).toBe('')
    expect(supplierSelectValue(null)).toBe('')
    expect(supplierSelectValue(undefined)).toBe('')
  })

  it('goes back into the form as a number', () => {
    expect(supplierIdFromSelect('2')).toBe(2)
    expect(supplierIdFromSelect('')).toBe(0)
    expect(supplierIdFromSelect(undefined)).toBe(0)
    expect(supplierIdFromSelect('x')).toBe(0)
  })
})

describe('a bulk order’s outcome', () => {
  const items = [
    item({ id: 1, custom_name: 'Cascade' }),
    item({ id: 2, custom_name: 'Star San' }),
    item({ id: 3, custom_name: 'Gypsum' }),
    item({ id: 4, custom_name: 'US-05' }),
  ]
  const refused = (message: string, status?: number) =>
    ({ status: 'rejected', reason: Object.assign(new Error(message), status ? { status } : {}) }) as const

  it('counts successes and 409s as done, and keeps the others with their reason', () => {
    const outcome = bulkOrderOutcome(items, [
      { status: 'fulfilled', value: {} },
      refused('This item is already shipped, so it cannot be marked as ordered now.', 409),
      refused('Supplier not found', 404),
      refused('Failed to fetch'),
    ])
    expect(outcome.doneIds).toEqual([1, 2])
    expect(outcome.failures).toEqual([
      { id: 3, name: 'Gypsum', reason: 'Supplier not found' },
      { id: 4, name: 'US-05', reason: 'Failed to fetch' },
    ])
  })

  it('gives a reason even for a refusal with no message', () => {
    const outcome = bulkOrderOutcome([items[0]], [{ status: 'rejected', reason: 'boom' }])
    expect(outcome.failures).toEqual([{ id: 1, name: 'Cascade', reason: 'Failed to mark as ordered' }])
  })

  it('says how many were ordered', () => {
    expect(itemsMarkedOrdered(1)).toBe('1 item marked as ordered')
    expect(itemsMarkedOrdered(3)).toBe('3 items marked as ordered')
  })
})

describe('the order header’s total', () => {
  it('is the total with VAT at the rows’ own rates, or nothing for an order with no cost', () => {
    // 2.1.1: `gross` from wantedOrderGroupInfo, each row at its own rate.
    expect(orderTotalIncVat({ total: 10, gross: 12.1 })).toBeCloseTo(12.1)
    expect(orderTotalIncVat({ total: 10 })).toBe(10)
    expect(orderTotalIncVat({ total: 0, gross: 0 })).toBeNull()
  })
})
