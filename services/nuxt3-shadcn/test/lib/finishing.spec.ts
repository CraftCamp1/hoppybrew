/**
 * After fermentation, the pure parts (docs/beverage-types.md): which of a
 * batch's rows went in at back-sweetening, the row the step writes, and the
 * request of the "how much juice" helper.
 *
 * The figures a batch carries (`finishing`) and the helper's answer are the
 * server's (`modules/must.py`, `tests/test_modules/test_must_finishing.py`):
 * no formula is repeated here, and the shared calculator contract file holds
 * the helper's request and answer on both sides.
 */
import { describe, expect, it } from 'vitest'

import { asBrewedKpis, asBrewedRows, type AsBrewed } from '@/composables/asBrewed'
import { averageRecipeAbv } from '@/composables/recipeAbv'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import {
  BACK_SWEETEN_STAGE,
  STABILISERS,
  STABILISE_RULE,
  MAX_TARGET_ABV,
  backSweetenPlanRequest,
  backSweetenRows,
  isBackSweetenRow,
  isFermentableSweetener,
  isStabiliseUse,
  parseGravity,
  parsePositive,
  stabilisedWording,
  sweetenerRowBody,
} from '@/lib/finishing'
import { batchMustRows, mustLitres, suggestedTreatmentGrams } from '@/lib/must'

const MUST = { id: 1, name: 'Apple juice', amount: 19, amount_is_weight: false, potential: 1.05, stage: null }
const SWEET_JUICE = {
  id: 2, name: 'Apple juice', amount: 1, amount_is_weight: false, potential: 1.048, stage: 'Back-sweeten',
}
const XYLITOL = {
  id: 3, name: 'Xylitol', amount: 0.2, amount_is_weight: true, not_fermentable: true, stage: ' back-sweeten ',
}
const BATCH = { batch_size: 20, inventory_fermentables: [MUST, SWEET_JUICE, XYLITOL] }

describe('which rows went in at back-sweetening', () => {
  it('reads the stage as the server does: any case, spaces around it', () => {
    expect(BACK_SWEETEN_STAGE).toBe('Back-sweeten')
    expect(isBackSweetenRow(SWEET_JUICE)).toBe(true)
    expect(isBackSweetenRow(XYLITOL)).toBe(true)
    expect(isBackSweetenRow(MUST)).toBe(false)
    expect(isBackSweetenRow({ stage: 'Primary' })).toBe(false)
    expect(isBackSweetenRow(null)).toBe(false)
  })

  it('keeps them out of the starting must, and so out of its litres', () => {
    expect(batchMustRows(BATCH).map((row) => row.id)).toEqual([1])
    expect(backSweetenRows(BATCH).map((row) => row.id)).toEqual([2, 3])
    // 19 L of must: the litre it was sweetened with is not must.
    expect(mustLitres(BATCH)).toBe(19)
    expect(backSweetenRows(null)).toEqual([])
  })

  it('knows which of them the yeast can eat', () => {
    expect(isFermentableSweetener(SWEET_JUICE)).toBe(true)
    expect(isFermentableSweetener(XYLITOL)).toBe(false)
    expect(isFermentableSweetener(MUST)).toBe(false)
  })
})

describe('the row the Back-sweeten step writes', () => {
  it('is litres of juice with its gravity', () => {
    expect(sweetenerRowBody({ kind: 'juice', name: ' Apple juice ', amount: 1.5, juiceSg: 1.048 }, '7')).toEqual({
      name: 'Apple juice',
      type: 'Juice',
      amount: 1.5,
      amount_is_weight: false,
      potential: 1.048,
      yield_: null,
      not_fermentable: false,
      stage: 'Back-sweeten',
      batch_id: 7,
    })
  })

  it('is kilograms of sugar, or of a sweetener the yeast leaves alone', () => {
    expect(sweetenerRowBody({ kind: 'sugar', name: 'Honey', amount: 0.3 }, 7)).toMatchObject({
      type: 'Sugar', amount_is_weight: true, potential: null, yield_: 100, not_fermentable: false,
    })
    expect(sweetenerRowBody({ kind: 'sweetener', name: 'Xylitol', amount: 0.2 }, 7)).toMatchObject({
      type: 'Sugar', amount_is_weight: true, not_fermentable: true, stage: 'Back-sweeten',
    })
  })
})

describe('what the helper asks', () => {
  const form = (over: Record<string, unknown> = {}) => ({
    mode: 'gravity' as 'gravity' | 'abv',
    volume: 19 as number | null,
    gravity: 1.0 as number | null,
    juiceGravity: 1.048 as number | null,
    originalGravity: 1.05 as number | null,
    target: 1.004 as number | null,
    ...over,
  })

  it('is the cider, the juice and a target gravity', () => {
    expect(backSweetenPlanRequest(form())).toEqual({
      body: { volume_l: 19, gravity: 1, juice_gravity: 1.048, original_gravity: 1.05, target_gravity: 1.004 },
    })
  })

  it('leaves an OG it does not have out, for a gravity target', () => {
    expect(backSweetenPlanRequest(form({ originalGravity: null }))).toEqual({
      body: { volume_l: 19, gravity: 1, juice_gravity: 1.048, target_gravity: 1.004 },
    })
  })

  it('is a target ABV, with the juice only if its gravity is known', () => {
    expect(backSweetenPlanRequest(form({ mode: 'abv', target: 6 }))).toEqual({
      body: { volume_l: 19, gravity: 1, juice_gravity: 1.048, original_gravity: 1.05, target_abv: 6 },
    })
    expect(backSweetenPlanRequest(form({ mode: 'abv', target: 6, juiceGravity: null }))).toEqual({
      body: { volume_l: 19, gravity: 1, original_gravity: 1.05, target_abv: 6 },
    })
  })

  it('names the box it still needs instead of asking', () => {
    const problem = (over: Record<string, unknown>) =>
      (backSweetenPlanRequest(form(over)) as { problem: string }).problem
    expect(problem({ volume: null })).toBe('Fill in the volume before, below.')
    expect(problem({ gravity: null })).toBe('Fill in the gravity before, below.')
    expect(problem({ juiceGravity: null })).toBe('Fill in the gravity of the juice.')
    expect(problem({ target: null })).toBe('A gravity is a number like 1.006.')
    expect(problem({ mode: 'abv', target: 6, originalGravity: null })).toContain('needs the measured OG')
    expect(problem({ mode: 'abv', target: null })).toBe('An ABV is a number like 5.5.')
    expect(problem({ mode: 'abv', target: MAX_TARGET_ABV + 1 })).toBe('An ABV is a number like 5.5.')
  })

  it('reads what was typed', () => {
    expect(parsePositive('1,5')).toBe(1.5)
    expect(parsePositive('0')).toBeNull()
    expect(parsePositive('')).toBeNull()
    expect(parsePositive('abc')).toBeNull()
    expect(parseGravity('1.004')).toBe(1.004)
    expect(parseGravity('1004')).toBeNull()
    expect(parseGravity('0.9')).toBeNull()
  })
})

describe('what a cider is stabilised with', () => {
  it('is sorbate first, then Campden, by the starter library\'s names and doses', () => {
    expect(STABILISERS.map((s) => s.name)).toEqual([
      'Potassium sorbate (E202)',
      'Campden (potassium metabisulphite, E224)',
    ])
    expect(suggestedTreatmentGrams(STABILISERS[0]!, 19)).toBe(3.8)
    expect(suggestedTreatmentGrams(STABILISERS[1]!, 19)).toBe(1.9)
  })

  it('says that sorbate does the work and Campden alone is not enough', () => {
    expect(STABILISE_RULE).toContain('Sorbate does the work')
    expect(STABILISE_RULE).toContain('Campden alone is not enough')
  })

  it('finds the additives by their use', () => {
    expect(isStabiliseUse(' stabilise ')).toBe(true)
    expect(isStabiliseUse('Must')).toBe(false)
    expect(isStabiliseUse(null)).toBe(false)
  })
})

describe('how a stabilised cider is named', () => {
  it('says when the batch shows that sorbate was left out', () => {
    expect(stabilisedWording({ stabilised: false, sorbate: null })).toBe('')
    expect(stabilisedWording({ stabilised: true, sorbate: null })).toBe('stabilised')
    expect(stabilisedWording({ stabilised: true, sorbate: true })).toBe('stabilised')
    expect(stabilisedWording({ stabilised: true, sorbate: false })).toBe('stabilised without sorbate')
  })
})

describe('the figures of a back-sweetened cider', () => {
  const fig = (key: string, label: string, value: number | null, note: string | null = null) =>
    ({ key, label, unit: key.startsWith('abv') || key === 'attenuation' ? '%' : '', value, planned: null, status: 'measured', note }) as never
  const SWEETENED: AsBrewed = {
    basis: null,
    figures: [
      fig('og', 'Original gravity', 1.05),
      fig('fg', 'Final gravity', 1.004, 'The gravity after back-sweetening.'),
      fig('abv_fermented', 'Fermented ABV', 6.56),
      fig('abv', 'Final ABV', 6.23),
      fig('attenuation', 'Apparent attenuation', 100, 'To the gravity before back-sweetening.'),
    ],
  }

  it('lists the fermented and the final ABV as rows, to one decimal', () => {
    const rows = asBrewedRows(SWEETENED)
    expect(rows.map((row) => [row.key, row.label, row.value])).toEqual([
      ['og', 'Original gravity', '1.050'],
      ['fg', 'Final gravity', '1.004'],
      ['abv_fermented', 'Fermented ABV', '6.6 %'],
      ['abv', 'Final ABV', '6.2 %'],
      ['attenuation', 'Apparent attenuation', '100 %'],
    ])
  })

  it('names both on the strip above the chart', () => {
    expect(asBrewedKpis(SWEETENED).map((kpi) => [kpi.label, kpi.value])).toEqual([
      ['OG', '1.050'],
      ['FG', '1.004'],
      ['Fermented ABV', '6.6 %'],
      ['Final ABV', '6.2 %'],
    ])
  })

  it('leaves a beer\'s one ABV called ABV', () => {
    const beer: AsBrewed = { basis: 'fermenter', figures: [fig('abv', 'ABV', 5.3)] }
    expect(asBrewedKpis(beer).map((kpi) => kpi.label)).toEqual(['ABV'])
  })
})

describe('the recipe list\'s average ABV', () => {
  it('is the mean of the list it is given, so of the chosen type only', () => {
    const beers = [{ abv: 5 }, { est_abv: 6 }]
    const ciders = [{ abv: 7 }, { abv: null, est_abv: 8 }]
    expect(averageRecipeAbv([...beers, ...ciders])).toBe(6.5)
    expect(averageRecipeAbv(ciders)).toBe(7.5)
    expect(averageRecipeAbv(beers)).toBe(5.5)
  })

  it('counts a recipe with no ABV as 0, as before, and an empty list as 0', () => {
    expect(averageRecipeAbv([{ abv: 6 }, {}])).toBe(3)
    expect(averageRecipeAbv([])).toBe(0)
  })
})

describe('what the planning page says by drink', () => {
  it('keeps the pitch calculator for a beer and gives a cider a line of its own', () => {
    expect(beverageTypeDefinition('beer').pitching).toEqual({ calculator: true, note: null })
    const cider = beverageTypeDefinition('cider').pitching
    expect(cider.calculator).toBe(false)
    expect(cider.note).toContain('sachet')
  })

  it('says where a batch already is in the drink\'s own words', () => {
    expect(beverageTypeDefinition('beer').brewDay.inProgress).toBe('in Brew Day')
    expect(beverageTypeDefinition('cider').brewDay.inProgress).toBe('on its must day')
  })
})
