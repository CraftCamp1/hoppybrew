/**
 * What the pages know about a must (`lib/must.ts`): which rows are litres,
 * Brix to specific gravity, the sweeteners yeast leaves alone and the
 * preservative warning. The gravity of the must itself is the server's
 * (`modules/must.py`) and is not repeated here.
 */
import { describe, expect, it } from 'vitest'

import {
  JUICE_TYPE,
  PRESERVATIVE_WARNING,
  brixToSg,
  isLitres,
  isNonFermentableSweetener,
  juicesWithPreservatives,
  mustAmount,
  mustTotals,
} from '@/lib/must'

describe('Brix to specific gravity', () => {
  it('agrees with the server helper at the points worked by hand', () => {
    // 1 + B / (258.6 - (B / 258.2) x 227.1), as unit_conversions.plato_to_sg.
    // 10: 258.6 - 8.7955 = 249.8045; 10 / 249.8045 = 0.04003 -> 1.0400
    expect(brixToSg(10)).toBe(1.04)
    // 20: 258.6 - 17.5910 = 241.0090; 20 / 241.0090 = 0.08298 -> 1.0830
    expect(brixToSg(20)).toBe(1.083)
    expect(brixToSg(0)).toBe(1)
  })

  it('puts a shop apple juice where its label does', () => {
    // 11.5 Brix: 258.6 - 10.1148 = 248.4852; 11.5 / 248.4852 = 0.04628
    expect(brixToSg(11.5)).toBe(1.0463)
  })
})

describe('a row of a must', () => {
  const juice = { name: 'Apple juice', type: JUICE_TYPE, amount: 20, amount_is_weight: false, potential: 1.047 }
  const sugar = { name: 'Sugar', type: 'Sugar', amount: 0.5, amount_is_weight: true }
  const oldRow = { name: 'Honey', type: 'Sugar', amount: 1.25 }

  it('is litres only when it says so', () => {
    expect(isLitres(juice)).toBe(true)
    expect(isLitres(sugar)).toBe(false)
    // A row from before the column existed is kilograms, as it always was.
    expect(isLitres(oldRow)).toBe(false)
    expect(isLitres({ amount_is_weight: null })).toBe(false)
  })

  it('shows its amount with its unit', () => {
    expect(mustAmount(juice)).toBe('20 L')
    expect(mustAmount(sugar)).toBe('0.5 kg')
    expect(mustAmount({ amount: 4.567, amount_is_weight: false })).toBe('4.57 L')
    expect(mustAmount({ amount: null })).toBe('0 kg')
  })

  it('totals the litres and the kilograms apart', () => {
    expect(mustTotals([juice, sugar, oldRow, { ...juice, amount: 3 }])).toEqual({ litres: 23, kg: 1.75 })
    expect(mustTotals(null)).toEqual({ litres: 0, kg: 0 })
  })
})

describe('sweeteners and preservatives', () => {
  it('knows the sweeteners yeast does not ferment by name', () => {
    for (const name of ['Lactose', 'Erythritol', 'Xylitol', 'Stevia', 'Milk sugar (lactose)']) {
      expect(isNonFermentableSweetener(name), name).toBe(true)
    }
    for (const name of ['Table sugar (sucrose)', 'Honey', 'Apple juice concentrate (70 Brix)', '', null]) {
      expect(isNonFermentableSweetener(name), String(name)).toBe(false)
    }
  })

  it('picks out the juices whose label lists a preservative', () => {
    const rows = [
      { name: 'Shop juice', has_preservatives: true },
      { name: 'Pressed juice', has_preservatives: false },
      { name: 'Unknown juice', has_preservatives: null },
      { name: 'Old row' },
    ]
    expect(juicesWithPreservatives(rows).map((row) => row.name)).toEqual(['Shop juice'])
    expect(juicesWithPreservatives(undefined)).toEqual([])
  })

  it('says that fermentation may not start', () => {
    expect(PRESERVATIVE_WARNING).toContain('fermentation may not start')
  })
})
