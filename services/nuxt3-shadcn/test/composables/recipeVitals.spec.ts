/**
 * Which OG, FG and ABV a recipe is shown with, and when each is an estimate
 * (`recipeVitals`), and how the edit form's gravity boxes are sent.
 */
import { describe, expect, it } from 'vitest'
import { gravityBoxValue, recipeVitals } from '@/composables/recipeVitals'
import { storedColourIn } from '@/lib/colour'

describe('recipeVitals', () => {
  it('prefers the recipe\'s own figures and marks a fallback as an estimate', () => {
    const v = recipeVitals({ og: 1.05, fg: null as unknown as undefined, est_og: 1.06, est_fg: 1.012, est_abv: 5 })
    expect(v.og).toEqual({ value: 1.05, estimated: false })
    expect(v.fg).toEqual({ value: 1.012, estimated: true })
    expect(v.abv).toEqual({ value: 5, estimated: true })
  })

  it('does not call an ABV from the stated OG and FG an estimate', () => {
    expect(recipeVitals({ og: 1.05, fg: 1.01, est_abv: 5.25 }).abv).toEqual({ value: 5.25, estimated: false })
  })

  it('is empty, never NaN, for a bare recipe', () => {
    expect(recipeVitals({})).toEqual({
      og: { value: null, estimated: false },
      fg: { value: null, estimated: false },
      abv: { value: null, estimated: false },
    })
    expect(recipeVitals(null).og.value).toBeNull()
  })

  it('keeps a stated 0 ABV rather than falling through', () => {
    expect(recipeVitals({ abv: 0, est_abv: 5 }).abv).toEqual({ value: 0, estimated: false })
  })
})

describe('gravityBoxValue', () => {
  it('is null for an empty box, a number for a gravity, and the text otherwise', () => {
    expect(gravityBoxValue('')).toBeNull()
    expect(gravityBoxValue('  ')).toBeNull()
    expect(gravityBoxValue('1.050')).toBe(1.05)
    expect(gravityBoxValue('1,048')).toBe(1.048)
    expect(gravityBoxValue(1.044)).toBe(1.044)
    expect(gravityBoxValue('abc')).toBe('abc')
  })
})

describe('storedColourIn', () => {
  it('shows the stored SRM as SRM or converts it to EBC', () => {
    expect(storedColourIn(10, 'srm')).toBe(10)
    expect(storedColourIn(10, 'ebc')).toBeCloseTo(19.7)
    expect(storedColourIn(null, 'ebc')).toBeNull()
    expect(storedColourIn(undefined, 'srm')).toBeNull()
  })
})
