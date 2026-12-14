/**
 * `numberOrDash` tells "not recorded" from "recorded as zero" (#422).
 *
 * The recipe page had two idioms for this and they disagreed about a stored 0:
 * one card printed "0.0", the card beside it printed "--". The pages are
 * covered in recipeDetailTruth.spec.ts and recipeListTruth.spec.ts; this is
 * the rule itself, so the three cases cannot be collapsed again.
 */
import { describe, expect, it } from 'vitest'

import { numberOrDash } from '@/composables/numberOrDash'

describe('numberOrDash', () => {
  it('reads NULL and undefined as "not recorded"', () => {
    expect(numberOrDash(null)).toBe('--')
    expect(numberOrDash(undefined)).toBe('--')
    expect(numberOrDash(null, 1)).toBe('--')
  })

  it('reads a stored 0 as 0, with or without decimals', () => {
    expect(numberOrDash(0)).toBe('0')
    expect(numberOrDash(0, 0)).toBe('0')
    expect(numberOrDash(0, 1)).toBe('0.0')
  })

  it('formats any other number', () => {
    expect(numberOrDash(6.24, 1)).toBe('6.2')
    expect(numberOrDash(54.6, 0)).toBe('55')
    // No decimals asked for: the number as it is stored.
    expect(numberOrDash(20)).toBe('20')
    expect(numberOrDash(20.5)).toBe('20.5')
  })

  it('takes the caller\'s dash', () => {
    expect(numberOrDash(null, 1, '—')).toBe('—')
    expect(numberOrDash(0, 1, '—')).toBe('0.0')
  })

  it('never prints NaN', () => {
    expect(numberOrDash(Number.NaN, 1)).toBe('--')
    expect(numberOrDash('', 1)).toBe('--')
    expect(numberOrDash('abc', 1)).toBe('--')
    // A number the API sent as a string is still a number.
    expect(numberOrDash('20.5', 1)).toBe('20.5')
  })
})
