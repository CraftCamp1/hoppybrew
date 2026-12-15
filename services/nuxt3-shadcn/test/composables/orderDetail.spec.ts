/**
 * The pure helpers of the order page, moved out of
 * pages/inventory/orders/[ref].vue into composables/orderDetail.ts (#66).
 */
import { describe, expect, it } from 'vitest'

import {
  ORDER_PREV_STATUS,
  formatOrderBytes,
  formatOrderCurrency,
  formatOrderDate,
  orderAllOf,
  orderFileIcon,
  orderItemName,
  orderShipDialogText,
  orderStatusOf,
} from '@/composables/orderDetail'
import type { WantedItem, WantedItemStatus } from '@/composables/useInventoryLedger'

const row = (status: WantedItemStatus, over: Partial<WantedItem> = {}): WantedItem => ({
  id: 1,
  quantity: 1,
  priority: 'normal',
  status,
  created_at: '',
  updated_at: '',
  ...over,
})

describe('orderStatusOf', () => {
  it('is ordered with no rows, or while nothing has shipped', () => {
    expect(orderStatusOf([])).toBe('ordered')
    expect(orderStatusOf([row('ordered'), row('wanted')])).toBe('ordered')
  })

  it('is partly shipped, shipped, or received as the rows move on', () => {
    expect(orderStatusOf([row('ordered'), row('shipped')])).toBe('partially_shipped')
    expect(orderStatusOf([row('received'), row('shipped')])).toBe('shipped')
    expect(orderStatusOf([row('received'), row('received')])).toBe('received')
  })
})

describe('the row helpers', () => {
  it('names a row by its own name, then its product, then its stock item', () => {
    expect(orderItemName(row('ordered', { custom_name: 'A', product_name: 'B' }))).toBe('A')
    expect(orderItemName(row('ordered', { product_name: 'B', stock_item_name: 'C' }))).toBe('B')
    expect(orderItemName(row('ordered', { stock_item_name: 'C' }))).toBe('C')
    expect(orderItemName(row('ordered'))).toBe('Unknown Item')
  })

  it('steps shipped and ordered rows back, never a received one', () => {
    expect(ORDER_PREV_STATUS.shipped).toBe('ordered')
    expect(ORDER_PREV_STATUS.ordered).toBe('wanted')
    expect(ORDER_PREV_STATUS.received).toBeUndefined()
  })

  it('counts "the 1 item" and "all 2 items"', () => {
    expect(orderAllOf(1, 'item')).toBe('the 1 item')
    expect(orderAllOf(2, 'item')).toBe('all 2 items')
    expect(orderShipDialogText(1)).toBe('The 1 ordered item will be marked as shipped')
    expect(orderShipDialogText(3)).toBe('All 3 ordered items will be marked as shipped')
  })
})

describe('the formatters', () => {
  it('sizes files in B, KB and MB, and nothing for none', () => {
    expect(formatOrderBytes(undefined)).toBe('')
    expect(formatOrderBytes(0)).toBe('')
    expect(formatOrderBytes(512)).toBe('512 B')
    expect(formatOrderBytes(2048)).toBe('2.0 KB')
    expect(formatOrderBytes(3 * 1024 * 1024)).toBe('3.0 MB')
  })

  it('picks the image icon for images and the text icon otherwise', () => {
    expect(orderFileIcon('image/png')).toBe('lucide:image')
    expect(orderFileIcon('application/pdf')).toBe('lucide:file-text')
    expect(orderFileIcon(undefined)).toBe('lucide:file-text')
  })

  it('shows euros the German way and a dash for nothing', () => {
    expect(formatOrderCurrency(49.9).replace(/\s/g, ' ')).toBe('49,90 €')
    expect(formatOrderCurrency(0)).toBe('–')
    expect(formatOrderCurrency(null)).toBe('–')
    expect(formatOrderCurrency(Number.NaN)).toBe('–')
  })

  it('shows dates as "2 Dec 2026" (en-GB) and a dash for none', () => {
    expect(formatOrderDate('2026-12-02T10:00:00Z')).toBe('2 Dec 2026')
    expect(formatOrderDate(undefined)).toBe('–')
  })
})
