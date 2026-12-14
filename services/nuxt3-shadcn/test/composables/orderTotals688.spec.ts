/**
 * An order's totals at each row's own VAT rate and currency (#688).
 *
 * Until #688 every `order_cost` was EUR without VAT at one flat 20 %, so a
 * Hungarian order (27 %, charged in HUF) or a Belgian one (21 %) totalled
 * wrong. A row now carries `vat_rate`, `order_cost_gross`, `currency` and
 * `original_cost_gross`; a row from before has none of them and must total
 * exactly what it did.
 */
import { describe, expect, it } from 'vitest'

import {
  formatMoney,
  orderCostTotals,
  originalsText,
  rowCost,
  vatLabel,
} from '@/composables/orderTotals'

describe('orderCostTotals', () => {
  it('totals a row from before #688 at 20 %, as the page always did', () => {
    const rows = [{ order_cost: 40 }, { order_cost: '9.90' }]
    const totals = orderCostTotals(rows)
    expect(totals.exVat).toBeCloseTo(49.9, 10)
    expect(totals.gross).toBeCloseTo(49.9 * 1.2, 10)
    expect(totals.rates).toEqual([0.2])
    expect(totals.originals).toEqual([])
    expect(vatLabel(totals.rates)).toBe('VAT 20%')
  })

  it('uses the gross amount the invoice charged when there is one', () => {
    const totals = orderCostTotals([
      { order_cost: '10.00', vat_rate: '0.2100', order_cost_gross: '12.10' },
      { order_cost: '5.66', vat_rate: '0.0600', order_cost_gross: '6.00' },
    ])
    expect(totals.gross).toBeCloseTo(18.1, 10)
    expect(totals.exVat).toBeCloseTo(15.66, 10)
    expect(vatLabel(totals.rates)).toBe('VAT 6%–21%')
  })

  it('works the gross out at the row’s own rate when none is stored', () => {
    expect(rowCost({ order_cost: 100, vat_rate: '0.27' })).toEqual({ exVat: 100, gross: 127 })
  })

  it('keeps what was charged in another currency', () => {
    const totals = orderCostTotals([
      { order_cost: '20.16', vat_rate: '0.27', order_cost_gross: '25.60', currency: 'HUF', original_cost_gross: '10160.00' },
      { order_cost: '5.04', vat_rate: '0.27', order_cost_gross: '6.40', currency: 'HUF', original_cost_gross: '2540.00' },
    ])
    expect(totals.gross).toBeCloseTo(32, 10)
    expect(totals.originals).toEqual([{ currency: 'HUF', gross: 12700 }])
    expect(originalsText(totals)).toBe(formatMoney(12700, 'HUF'))
    expect(originalsText(totals)).toContain('HUF')
  })

  it('counts a discount against the order and skips a row with no cost', () => {
    const totals = orderCostTotals([
      { order_cost: 10, order_cost_gross: 12, vat_rate: 0.2 },
      { order_cost: -1, order_cost_gross: -1.2, vat_rate: 0.2 },
      { order_cost: null },
    ])
    expect(totals.gross).toBeCloseTo(10.8, 10)
    expect(totals.vat).toBeCloseTo(1.8, 10)
  })
})

describe('the order page’s labels', () => {
  it('keeps "VAT" alone for an order all at the old 20 %', async () => {
    const { orderPageVatLabel, rowOriginalText } = await import('@/composables/orderTotals')
    expect(orderPageVatLabel([0.2])).toBe('VAT')
    expect(orderPageVatLabel([0.27])).toBe('VAT 27%')
    expect(rowOriginalText({ currency: 'EUR', original_cost_gross: null })).toBe('')
    expect(rowOriginalText({ currency: 'HUF', original_cost_gross: '2540.00' })).toMatch(/2\.540(,00)?\sHUF incl\. VAT/)
  })
})
