/**
 * One rule for which ABV a recipe is shown with.
 *
 * The recipe list preferred `est_abv`, the recipe page `abv`. This is the
 * recipe page's order, and both pages call it; the page-level halves are in
 * `test/pages/recipeListTruth.spec.ts` and `recipeDetailTruth.spec.ts`.
 */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { recipeDisplayAbv } from '@/composables/recipeAbv'

describe('recipeDisplayAbv', () => {
  it('prefers the stated ABV over the estimated one', () => {
    expect(recipeDisplayAbv({ abv: 6.2, est_abv: 5.4 })).toBe(6.2)
  })

  it('falls back to the estimate when no ABV is stated', () => {
    expect(recipeDisplayAbv({ abv: null, est_abv: 5.4 })).toBe(5.4)
    expect(recipeDisplayAbv({ est_abv: 5.4 })).toBe(5.4)
  })

  it('keeps a stored 0 rather than falling through (#422)', () => {
    expect(recipeDisplayAbv({ abv: 0, est_abv: 5.4 })).toBe(0)
    expect(recipeDisplayAbv({ abv: null, est_abv: 0 })).toBe(0)
  })

  it('is null when the recipe has neither, or there is no recipe', () => {
    expect(recipeDisplayAbv({ abv: null, est_abv: null })).toBeNull()
    expect(recipeDisplayAbv({})).toBeNull()
    expect(recipeDisplayAbv(null)).toBeNull()
    expect(recipeDisplayAbv(undefined)).toBeNull()
  })
})

const sourceOf = (file: string) =>
  readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', '..', file), 'utf8')

// The recipe page shows its ABV in the Vital Statistics card since the page
// was split (#66).
describe.each(['pages/recipes/index.vue', 'components/recipe/detail/RecipeDetailVitalsCard.vue'])(
  '%s',
  (file) => {
    const source = sourceOf(file)

    it('asks the shared helper', () => {
      expect(source).toContain('recipeDisplayAbv(')
    })

    it('does not put est_abv ahead of abv anywhere', () => {
      expect(source).not.toMatch(/est_abv\s*(\?\?|\|\|)\s*\w+\.abv\b/)
    })
  }
)

describe('pages/recipes/[id]/index.vue', () => {
  it('does not put est_abv ahead of abv anywhere', () => {
    expect(sourceOf('pages/recipes/[id]/index.vue')).not.toMatch(
      /est_abv\s*(\?\?|\|\|)\s*\w+\.abv\b/
    )
  })
})
