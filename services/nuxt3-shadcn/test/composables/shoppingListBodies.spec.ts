/**
 * What the shopping list and the order page send through `useInventoryLedger`
 * (#538, second part).
 *
 * The receive forms start with `expiry_date: ''` and `manufacture_date: ''`,
 * and the ship forms with `expected_delivery: ''`. `ReceiveOrder` and
 * `MarkAsShipped` declare those as `Optional[date]`, which refuses an empty
 * string. So receiving an item without both dates filled in, or marking it
 * shipped without a delivery date, got a 422. A cleared cost field (`''`) was
 * refused the same way. The forms below are the ones
 * pages/inventory/shopping-list/index.vue, shopping-list/[id].vue and
 * orders/[ref].vue start from. The real ledger runs over a stubbed `fetch`, so
 * the body checked is the one the app sends.
 * `services/backend/tests/test_endpoints/test_shopping_list_bodies.py` posts
 * the same bodies to the real endpoints.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  useInventoryLedger,
  type MarkAsShippedInput,
  type ReceiveOrderInput,
} from '@/composables/useInventoryLedger'

let sent: { url: string; method: string; body: any }[] = []

beforeEach(() => {
  sent = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      sent.push({
        url,
        method: init.method || 'GET',
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      return { ok: true, status: 200, json: async () => ({ id: 1 }) }
    })
  )
})

afterEach(() => vi.unstubAllGlobals())

const last = () => sent.at(-1)!

/** The receive dialog as it opens for a wanted item of 500 g. */
const receiveForm = (): ReceiveOrderInput => ({
  received_quantity: 500,
  unit: 'g',
  unit_cost: 0.01,
  lot_number: '',
  expiry_date: '',
  manufacture_date: '',
  storage_location: '',
  stock_item_name: 'Cascade',
  create_stock_item: true,
  notes: '',
})

/** The ship dialog with nothing filled in. */
const shipForm = (): MarkAsShippedInput => ({ tracking_number: '', expected_delivery: '', notes: '' })

describe('Receive', () => {
  it('sends the empty dates and fields of the dialog as null, not ""', async () => {
    await useInventoryLedger().receiveOrder(7, receiveForm())

    expect(last().url).toMatch(/\/api\/inventory\/wanted\/7\/receive$/)
    expect(last().body).toEqual({
      received_quantity: 500,
      unit: 'g',
      unit_cost: 0.01,
      lot_number: null,
      expiry_date: null,
      manufacture_date: null,
      storage_location: null,
      stock_item_name: 'Cascade',
      create_stock_item: true,
      notes: null,
    })
  })

  it('keeps the dates that were filled in', async () => {
    await useInventoryLedger().receiveOrder(7, {
      ...receiveForm(),
      expiry_date: '2027-06-30',
      lot_number: 'L-9',
    })
    expect(last().body).toMatchObject({
      expiry_date: '2027-06-30',
      manufacture_date: null,
      lot_number: 'L-9',
    })
  })

  it("leaves out create_stock_item when it is not set, so the server's default applies", async () => {
    const { create_stock_item: _unset, ...form } = receiveForm()
    await useInventoryLedger().receiveOrder(7, form)
    expect('create_stock_item' in last().body).toBe(false)
  })
})

describe('Mark as shipped', () => {
  it('sends an empty expected delivery, tracking number and note as null', async () => {
    await useInventoryLedger().markAsShipped(7, shipForm())

    expect(last().url).toMatch(/\/api\/inventory\/wanted\/7\/ship$/)
    expect(last().body).toEqual({ tracking_number: null, expected_delivery: null, notes: null })
  })

  it('sends a filled-in delivery date', async () => {
    await useInventoryLedger().markAsShipped(7, { ...shipForm(), expected_delivery: '2026-12-20' })
    expect(last().body.expected_delivery).toBe('2026-12-20')
  })

  it("is the same body for the order page's per-item button, which sends {}", async () => {
    await useInventoryLedger().markAsShipped(7, {})
    expect(last().body).toEqual({ tracking_number: null, expected_delivery: null, notes: null })
  })
})

describe('Mark as ordered', () => {
  it('sends an empty reference, a cleared cost and an empty note as null', async () => {
    await useInventoryLedger().markAsOrdered(7, {
      supplier_id: 3,
      order_reference: '',
      order_cost: '',
      notes: '',
    })

    expect(last().url).toMatch(/\/api\/inventory\/wanted\/7\/order$/)
    expect(last().body).toEqual({
      supplier_id: 3,
      order_reference: null,
      order_cost: null,
      notes: null,
    })
  })

  it('keeps a cost of 0 and takes a supplier picked as a string', async () => {
    await useInventoryLedger().markAsOrdered(7, { supplier_id: '3', order_cost: 0 })
    expect(last().body).toMatchObject({ supplier_id: 3, order_cost: 0 })
  })
})

describe('Add to the shopping list', () => {
  it('sends empty optional fields and ids as null, and only the declared keys', async () => {
    await useInventoryLedger().addToShoppingList({
      custom_name: 'Crystal 60',
      product_id: null,
      stock_item_id: 0,
      category: '',
      quantity: 2,
      unit: 'kg',
      reason: '',
      priority: 'normal',
      estimated_cost: '',
      notes: '',
      // Not a field of the endpoint (it refuses unknown keys).
      ...({ product_name: 'ignored' } as object),
    })

    expect(last().url).toMatch(/\/api\/inventory\/wanted$/)
    expect(last().body).toEqual({
      custom_name: 'Crystal 60',
      product_id: null,
      stock_item_id: null,
      quantity: 2,
      unit: 'kg',
      reason: null,
      priority: 'normal',
      estimated_cost: null,
      notes: null,
    })
  })

  it('sends what a batch page asks for unchanged', async () => {
    const item = {
      stock_item_id: 4,
      category: 'hop',
      quantity: 100,
      unit: 'g',
      reason: 'For batch #12',
      priority: 'high' as const,
      recipe_id: 9,
    }
    await useInventoryLedger().addToShoppingList(item)
    expect(last().body).toEqual(item)
  })
})

describe('Update a shopping-list row', () => {
  it('sends only the keys given, with an emptied field as null so it is cleared', async () => {
    // shopping-list/[id].vue's Save: the edit form as typed.
    await useInventoryLedger().updateWantedItem(7, {
      quantity: 3,
      unit: 'g',
      priority: 'normal',
      reason: '',
      notes: '',
      estimated_cost: '',
    })

    expect(last().method).toBe('PUT')
    expect(last().body).toEqual({
      quantity: 3,
      unit: 'g',
      priority: 'normal',
      reason: null,
      notes: null,
      estimated_cost: null,
    })
  })

  it("sends an order page edit's delivery date, and leaves out what it does not change", async () => {
    await useInventoryLedger().updateWantedItem(7, {
      ordered_from_supplier_id: undefined,
      tracking_number: 'TRK1',
      expected_delivery: '',
    })
    expect(last().body).toEqual({ tracking_number: 'TRK1', expected_delivery: null })

    await useInventoryLedger().updateWantedItem(7, { status: 'ordered' })
    expect(last().body).toEqual({ status: 'ordered' })
  })
})
