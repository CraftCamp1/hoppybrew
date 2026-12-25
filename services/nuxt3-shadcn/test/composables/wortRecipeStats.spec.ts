/** The figures Planning compares with the style: the recipe's own, never made up when it has them. */
import { describe, expect, it } from 'vitest'
import { wortRecipeStats } from '@/composables/batchPlanningPhase/ingredients'

describe('the planned figures of a beer', () => {
  it('are the estimates when nobody typed any, without a tail of decimals', () => {
    expect(wortRecipeStats({ og: null, fg: null, abv: null, est_og: 1.0744, est_fg: 1.0149, est_abv: 7.81, ibu: 34.32762055887149, est_color: 12.17 })).toEqual({
      abv: 7.81, ibu: 34.3, og: 1.0744, fg: 1.0149, color: 24,
    })
  })

  it('are what was typed over the estimates', () => {
    expect(wortRecipeStats({ og: 1.05, fg: 1.01, abv: 5.2, est_og: 1.0744, est_fg: 1.0149, est_abv: 7.81, ibu: 30 })).toMatchObject({ abv: 5.2, og: 1.05, fg: 1.01 })
  })
})
