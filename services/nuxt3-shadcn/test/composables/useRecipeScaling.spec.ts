/**
 * Scaling a recipe to another batch size (#452).
 *
 * The rules live in `useRecipeScaling` rather than in `ScaleRecipeSheet.vue`
 * so they can be tested here -- the same split as
 * `useBatchEquipmentSelection`. What is worth testing is not "the button
 * exists" but the three ways a scaler quietly goes wrong:
 *
 * 1. **The factor.** 15 -> 50 L is 10/3, not 3.33, and not 35 L added.
 * 2. **The refusals.** An empty box, a 0 and a recipe with no batch size must
 *    all leave the Apply button dead, because each would otherwise write
 *    something: 0 makes the factor infinite, and a missing batch size has no
 *    starting point at all.
 * 3. **The rows.** Two additions of the same hop at different times are two
 *    rows. Collapsing them by name is the mistake that would show a brewer
 *    one Citra line when the recipe has three.
 *
 * And the one the whole feature rests on: `beerIsUnchanged` must say *false*
 * when an estimate moves. If that check were written to pass whatever the
 * numbers do, the sheet's reassurance would be decoration.
 */

import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import { setLanguage } from '@/lib/translate'

import {
  buildAmountRows,
  finiteOrNull,
  formatQuantity,
  toleranceFor,
  useRecipeScaling,
  type ScalePreview,
} from '@/composables/useRecipeScaling'

/** A recipe shaped like `GET /recipes/{id}`: amounts as numbers, not strings. */
function makeRecipe(overrides: Record<string, any> = {}) {
  return {
    id: 7,
    name: 'Scaling subject',
    batch_size: 15,
    boil_size: 18,
    is_batch: false,
    og: 1.055,
    fg: 1.012,
    abv: 5.6,
    ibu: 38,
    est_color: 7.4,
    fermentables: [
      { id: 1, name: 'Pilsner malt', amount: 4.2 },
      { id: 2, name: 'Munich malt', amount: 0.8 },
    ],
    hops: [
      { id: 1, name: 'Citra', amount: 30, time: 10 },
      // The same hop again, later in the boil. Two rows, not one.
      { id: 2, name: 'Citra', amount: 50, time: 0 },
    ],
    miscs: [{ id: 1, name: 'Calcium chloride', amount: 3 }],
    yeasts: [{ id: 1, name: 'SafAle US-05', amount: 11.5 }],
    ...overrides,
  }
}

/** A `POST /recipes/{id}/scale` body for the recipe above at 50 L. */
function makePreview(overrides: Record<string, any> = {}): ScalePreview {
  const target = overrides.target_batch_size ?? 50
  const factor = target / 15
  return {
    original_batch_size: 15,
    target_batch_size: target,
    scale_factor: factor,
    scaled_recipe: {
      og: 1.055,
      fg: 1.012,
      batch_size: target,
      boil_size: 18 * factor,
      fermentables: [
        { name: 'Pilsner malt', amount: 4.2 * factor },
        { name: 'Munich malt', amount: 0.8 * factor },
      ],
      hops: [
        { name: 'Citra', amount: 30 * factor },
        { name: 'Citra', amount: 50 * factor },
      ],
      miscs: [{ name: 'Calcium chloride', amount: 3 * factor }],
      yeasts: [{ name: 'SafAle US-05', amount: 11.5 * factor }],
      ...(overrides.scaled_recipe ?? {}),
    },
    metrics: { abv: 5.6, ibu: 38, srm: 7.4, ...(overrides.metrics ?? {}) },
  }
}

/**
 * The "Now" column: the same endpoint at the size the recipe already is.
 *
 * Supplying it from a preview rather than from the recipe's stored estimates
 * is rule 6, and it is the correction the preview run forced -- see the
 * `beerIsUnchanged` block below.
 */
function makeBaseline(overrides: Record<string, any> = {}): ScalePreview {
  return makePreview({ target_batch_size: 15, ...overrides })
}

describe('the scale factor', () => {
  it('is the ratio of the two volumes, not their difference', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '50'
    expect(scaling.scaleFactor.value).toBeCloseTo(10 / 3, 12)
    expect(scaling.currentBatchSize.value).toBe(15)
    expect(scaling.targetBatchSize.value).toBe(50)
  })

  it('scales down as readily as up', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '5'
    expect(scaling.scaleFactor.value).toBeCloseTo(1 / 3, 12)
    expect(scaling.canScale.value).toBe(true)
  })

  it('handles a non-integer target', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '33.5'
    expect(scaling.scaleFactor.value).toBeCloseTo(33.5 / 15, 12)
  })
})

describe('what the button refuses', () => {
  it('has nothing to do while the box is empty', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = ''
    expect(scaling.targetBatchSize.value).toBeNull()
    expect(scaling.scaleFactor.value).toBeNull()
    expect(scaling.canScale.value).toBe(false)
  })

  it.each(['0', '-5', 'abc'])('refuses %s as a batch size', (typed) => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = typed
    expect(scaling.targetBatchSize.value).toBeNull()
    expect(scaling.canScale.value).toBe(false)
  })

  it('refuses a recipe with no batch size, and says why', () => {
    const scaling = useRecipeScaling(ref(makeRecipe({ batch_size: null })))
    scaling.targetInput.value = '50'
    expect(scaling.canScale.value).toBe(false)
    expect(scaling.blockedReason.value).toMatch(/does not say what batch size/)
  })

  it('refuses a recipe whose batch size is 0, which is not a volume', () => {
    const scaling = useRecipeScaling(ref(makeRecipe({ batch_size: 0 })))
    scaling.targetInput.value = '50'
    expect(scaling.canScale.value).toBe(false)
    expect(scaling.scaleFactor.value).toBeNull()
  })

  it('refuses the frozen copy a batch was brewed from', () => {
    const scaling = useRecipeScaling(ref(makeRecipe({ is_batch: true })))
    scaling.targetInput.value = '50'
    expect(scaling.canScale.value).toBe(false)
    expect(scaling.blockedReason.value).toMatch(/a batch was brewed from/)
  })

  it('refuses scaling to the size it already is', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '15'
    expect(scaling.scaleFactor.value).toBe(1)
    expect(scaling.canScale.value).toBe(false)
  })
})

describe('the before/after rows', () => {
  it('lists every amount in all four collections', () => {
    const rows = buildAmountRows(makeRecipe(), makePreview().scaled_recipe)
    expect(rows).toHaveLength(6)
    expect(rows.map((r) => r.kind)).toEqual([
      'Fermentables',
      'Fermentables',
      'Hops',
      'Hops',
      'Miscellaneous',
      'Yeast',
    ])
  })

  it('keeps two additions of the same hop apart', () => {
    const rows = buildAmountRows(makeRecipe(), makePreview().scaled_recipe)
    const citra = rows.filter((r) => r.name === 'Citra')
    expect(citra).toHaveLength(2)
    expect(citra[0].before).toBe(30)
    expect(citra[1].before).toBe(50)
    expect(citra[0].after).toBeCloseTo(30 * (50 / 15), 10)
    expect(citra[1].after).toBeCloseTo(50 * (50 / 15), 10)
  })

  it('labels fermentables in kilograms and hops in grams', () => {
    const rows = buildAmountRows(makeRecipe(), makePreview().scaled_recipe)
    expect(rows.find((r) => r.name === 'Pilsner malt')?.unit).toBe('kg')
    expect(rows.find((r) => r.name === 'Citra')?.unit).toBe('g')
  })

  it('shows a missing amount as missing rather than as 0', () => {
    const recipe = makeRecipe({ hops: [{ id: 1, name: 'Citra', amount: null }] })
    const rows = buildAmountRows(recipe, { hops: [{ name: 'Citra', amount: null }] })
    expect(rows[2].before).toBeNull()
    expect(formatQuantity(rows[2].before, 'g')).toBe('--')
  })

  it('is empty before a preview has arrived', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '50'
    expect(scaling.amountRows.value.every((r) => r.after === null)).toBe(true)
  })
})

describe('the claim that the beer did not change', () => {
  /** A sheet with both previews in, as it is once the two requests land. */
  function loaded(recipe = makeRecipe(), previewOverrides = {}) {
    const scaling = useRecipeScaling(ref(recipe))
    scaling.targetInput.value = '50'
    scaling.baseline.value = makeBaseline()
    scaling.preview.value = makePreview(previewOverrides)
    return scaling
  }

  it('holds when every estimate comes back the same', () => {
    expect(loaded().beerIsUnchanged.value).toBe(true)
  })

  it('is false when the bitterness moves', () => {
    const scaling = loaded(makeRecipe(), {
      metrics: { abv: 5.6, ibu: 31, srm: 7.4 },
    })
    expect(scaling.beerIsUnchanged.value).toBe(false)
  })

  it('is false when the gravity moves', () => {
    expect(
      loaded(makeRecipe(), { scaled_recipe: { og: 1.042 } }).beerIsUnchanged.value
    ).toBe(false)
  })

  it('is false for a gravity shift of a single point', () => {
    // The bug this test was written against: one shared tolerance of 0.05 was
    // sensible for ABV and absurd for gravity, where it spans 50 points. A
    // 1.055 -> 1.042 drop read as "unchanged, as it should be".
    expect(
      loaded(makeRecipe(), { scaled_recipe: { og: 1.056 } }).beerIsUnchanged.value
    ).toBe(false)
  })

  it('tolerates only what rounding could have done to the shown digits', () => {
    expect(toleranceFor(3)).toBeCloseTo(0.0005, 12) // gravity
    expect(toleranceFor(1)).toBeCloseTo(0.05, 12) // ABV, colour
    expect(toleranceFor(0)).toBeCloseTo(0.5, 12) // IBU
  })

  it('still calls a rounding-level difference unchanged', () => {
    const scaling = loaded(makeRecipe(), {
      metrics: { abv: 5.6 + 1e-9, ibu: 38 + 1e-9, srm: 7.4 },
    })
    expect(scaling.beerIsUnchanged.value).toBe(true)
  })

  it('says nothing at all before a preview has arrived', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '50'
    expect(scaling.beerIsUnchanged.value).toBeNull()
  })

  it('says nothing while only one of the two previews has landed', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '50'
    scaling.preview.value = makePreview()
    expect(scaling.beerIsUnchanged.value).toBeNull()
  })

  it('ignores the recipe\'s stored estimates entirely', () => {
    // Rule 6, and the bug the preview run found. Live recipe 18 stores
    // Brewfather's IBU of 89.2 while this app's Tinseth sum over the same hops
    // is 96.9. Reading "Now" off the stored value showed an 8 IBU jump that
    // scaling had nothing to do with -- so a stored value that disagrees with
    // the calculator must not reach this table at all.
    const scaling = loaded(makeRecipe({ ibu: 89.2, og: 1.2, abv: 99 }))
    expect(scaling.beerIsUnchanged.value).toBe(true)
    const ibu = scaling.metricComparison.value.find((r) => r.label === 'IBU')
    expect(ibu?.before).toBe(38)
    const og = scaling.metricComparison.value.find(
      (r) => r.label === 'Original gravity'
    )
    expect(og?.before).toBe(1.055)
  })

  it('does not call a missing estimate a change', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.targetInput.value = '50'
    scaling.baseline.value = makeBaseline({
      metrics: { abv: 5.6, ibu: null, srm: 7.4 },
    })
    scaling.preview.value = makePreview()
    expect(scaling.beerIsUnchanged.value).toBe(true)
  })
})

describe('reset', () => {
  it('prefills the box with the size the recipe is written for', () => {
    const scaling = useRecipeScaling(ref(makeRecipe()))
    scaling.preview.value = makePreview()
    scaling.errorMessage.value = 'something went wrong earlier'
    scaling.reset()
    expect(scaling.targetInput.value).toBe('15')
    expect(scaling.preview.value).toBeNull()
    expect(scaling.errorMessage.value).toBeNull()
    // Prefilled with the current size, so nothing is scalable until the brewer
    // changes it -- which is what makes an accidental Apply harmless.
    expect(scaling.canScale.value).toBe(false)
  })

  it('leaves the box empty when the recipe has no batch size', () => {
    const scaling = useRecipeScaling(ref(makeRecipe({ batch_size: null })))
    scaling.reset()
    expect(scaling.targetInput.value).toBe('')
  })
})

describe('the small helpers', () => {
  it.each([
    ['', null],
    [null, null],
    [undefined, null],
    ['abc', null],
    [NaN, null],
    [Infinity, null],
    ['12.5', 12.5],
    [0, 0],
  ])('finiteOrNull(%p) is %p', (input, expected) => {
    expect(finiteOrNull(input)).toBe(expected)
  })

  it.each(['sk', 'cs'] as const)('uses the decimal separator for %s', (language) => {
    setLanguage(language)
    try {
      expect(formatQuantity(16.666666, 'L')).toBe('16,67 L')
    } finally {
      setLanguage('en')
    }
  })

  it.each([
    [50, 'L', '50 L'],
    [16.666666, 'L', '16.67 L'],
    [4.2, 'kg', '4.2 kg'],
    [null, 'L', '--'],
  ])('formatQuantity(%p, %p) is %p', (value, unit, expected) => {
    expect(formatQuantity(value as number | null, unit)).toBe(expected)
  })
})
