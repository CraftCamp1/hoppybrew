/**
 * What Manage Inventory's Record Purchase, Record Usage and Adjust send (#538).
 *
 * Record Purchase always failed with a 422: its form starts with
 * `manufacture_date: ''` (the dialog has no field for it) and an empty expiry
 * date is `''` too, and the server's `Optional[date]` refuses an empty string.
 * Record Usage with the Batch ID left at its default of 0 got a 404 "Batch not
 * found". The real `useInventoryLedger` runs here over a stubbed `fetch`, with
 * the forms the dialogs start from, so the body checked is the one the app
 * sends. `services/backend/tests/test_endpoints/test_inventory_record_dialogs.py`
 * posts the same bodies to the real endpoints.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  adjustFormFor,
  emptyUsageForm,
  purchaseFormFor,
  purchaseFormForNewItem,
  emptyPurchaseForm,
  usageFormFor,
} from '@/composables/inventoryManage'
import { useInventoryLedger, type StockItem } from '@/composables/useInventoryLedger'

const ITEM: StockItem = {
  id: 4,
  name: 'Maris Otter',
  category: 'fermentable',
  default_unit: 'g',
  is_active: true,
  created_at: '',
  updated_at: '',
  current_stock: 50,
}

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

const lastBody = () => sent.at(-1)!.body

describe('Record Purchase', () => {
  it('sends the empty dates of an untouched form as null, not ""', async () => {
    await useInventoryLedger().recordPurchase(purchaseFormFor(ITEM))

    expect(sent.at(-1)!.url).toMatch(/\/api\/inventory\/transactions\/purchase$/)
    const body = lastBody()
    expect(body.manufacture_date).toBeNull()
    expect(body.expiry_date).toBeNull()
    expect(Object.values(body)).not.toContain('')
  })

  it('sends every empty optional field as null, and keeps what was filled in', async () => {
    await useInventoryLedger().recordPurchase({
      ...emptyPurchaseForm(),
      stock_item_id: 4,
      quantity: 500,
      unit_cost: 0.01,
      expiry_date: '2027-06-30',
      lot_number: 'L-77',
      transaction_date: '2026-12-10',
    })

    expect(lastBody()).toEqual({
      stock_item_id: 4,
      quantity: 500,
      unit: 'g',
      unit_cost: 0.01,
      currency: 'EUR',
      supplier_id: null,
      supplier_name: null,
      lot_number: 'L-77',
      expiry_date: '2027-06-30',
      manufacture_date: null,
      order_id: null,
      order_reference: null,
      transaction_date: '2026-12-10',
      notes: null,
    })
  })

  it('sends no supplier for an empty or 0 supplier id, and the id when one is chosen', async () => {
    const ledger = useInventoryLedger()
    for (const supplier_id of ['', 0, null, undefined]) {
      await ledger.recordPurchase({ ...purchaseFormFor(ITEM), supplier_id })
      expect(lastBody().supplier_id).toBeNull()
    }
    // A select hands back the option's value, which may be a string.
    await ledger.recordPurchase({ ...purchaseFormFor(ITEM), supplier_id: '3' })
    expect(lastBody().supplier_id).toBe(3)
  })

  it("leaves the currency out when it is empty, so the server's EUR applies", async () => {
    await useInventoryLedger().recordPurchase({ ...purchaseFormFor(ITEM), currency: '' })
    expect('currency' in lastBody()).toBe(false)

    const forNew = purchaseFormForNewItem({ ...ITEM, preferred_supplier_id: 3 }, emptyPurchaseForm(), [
      { id: 3, name: 'BrewShop', currency: 'CZK' },
    ])
    await useInventoryLedger().recordPurchase(forNew)
    expect(lastBody()).toMatchObject({ currency: 'CZK', supplier_id: 3, supplier_name: 'BrewShop' })
  })
})

describe('Record Usage', () => {
  it('sends the Batch ID as null when it is left at its default', async () => {
    await useInventoryLedger().recordUsage({ ...usageFormFor(ITEM), quantity: 30 })

    expect(sent.at(-1)!.url).toMatch(/\/api\/inventory\/transactions\/use$/)
    expect(lastBody()).toEqual({
      stock_item_id: 4,
      batch_id: null,
      quantity: 30,
      unit: 'g',
      lot_number: null,
      notes: null,
    })
  })

  it('sends null for a Batch ID of 0 or a cleared field, and the batch when one is given', async () => {
    const ledger = useInventoryLedger()
    for (const batch_id of [0, '', null, undefined, Number.NaN]) {
      await ledger.recordUsage({ ...emptyUsageForm(), stock_item_id: 4, quantity: 1, batch_id })
      expect(lastBody().batch_id).toBeNull()
    }
    await ledger.recordUsage({ ...usageFormFor(ITEM), quantity: 1, batch_id: 12 })
    expect(lastBody().batch_id).toBe(12)
  })
})

describe('Adjust', () => {
  it('sends an empty location and empty notes as null', async () => {
    await useInventoryLedger().recordAdjustment({ ...adjustFormFor(ITEM), reason: 'Counted' })

    expect(lastBody()).toEqual({
      stock_item_id: 4,
      new_quantity: 50,
      unit: 'g',
      reason: 'Counted',
      location: null,
      notes: null,
    })
  })
})
