/**
 * The frontend's colour conversions, held to the backend's numbers (#427).
 *
 * `lib/colour.ts` mirrors `services/backend/modules/colour.py`. Both read
 * `services/backend/tests/fixtures/colour_reference.json`, which cites where
 * each value comes from, so the two cannot drift apart the way the three
 * conversions #427 found had: 10 EBC was 5.46 degL in one place, 10 degL in
 * another and 4.31 degL by the standard relation.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  EBC_PER_SRM,
  STORED_MALT_COLOUR_UNIT,
  ebcToLovibond,
  ebcToSrm,
  ebcToSrmOrNull,
  lovibondToEbc,
  lovibondToSrm,
  srmToEbc,
  srmToEbcOrNull,
  srmToLovibond,
  storedColourToEbc,
} from '@/lib/colour'

const reference = JSON.parse(
  readFileSync(
    resolve(
      __dirname,
      '../../../backend/tests/fixtures/colour_reference.json'
    ),
    'utf-8'
  )
)

type Table = { tolerance: number; values: Array<[number, number]> }

const tables: Array<[string, (value: number) => number]> = [
  ['srm_to_ebc', srmToEbc],
  ['lovibond_to_srm', lovibondToSrm],
  ['srm_to_lovibond', srmToLovibond],
  ['ebc_to_lovibond', ebcToLovibond],
]

describe('lib/colour against the shared reference values', () => {
  it.each(tables)('%s', (name, convert) => {
    const table = reference[name] as Table
    expect(table.values.length).toBeGreaterThan(2)
    for (const [input, expected] of table.values) {
      expect(
        Math.abs(convert(input) - expected),
        `${name}(${input})`
      ).toBeLessThanOrEqual(table.tolerance)
    }
  })

  it('declares the same stored malt colour unit as the backend', () => {
    expect(STORED_MALT_COLOUR_UNIT).toBe(reference.stored_malt_colour_unit)
  })

  it('converts 10 EBC to 4.31 degL, the example in #427', () => {
    expect(ebcToLovibond(10)).toBeCloseTo(4.31, 2)
  })
})

describe('lib/colour round trips', () => {
  it('has one EBC/SRM ratio, so there and back is the same number', () => {
    // The beer-styles pages multiplied by 0.508 one way and by 1.97 the
    // other; 0.508 x 1.97 is 1.00076, so a style edited twice crept.
    for (const value of [1, 4.5, 12, 40, 79]) {
      expect(ebcToSrm(srmToEbc(value))).toBeCloseTo(value, 12)
      expect(srmToEbc(ebcToSrm(value))).toBeCloseTo(value, 12)
      expect(srmToLovibond(lovibondToSrm(value))).toBeCloseTo(value, 12)
      expect(ebcToLovibond(lovibondToEbc(value))).toBeCloseTo(value, 10)
    }
    expect(EBC_PER_SRM).toBe(1.97)
  })

  it('passes a missing colour through as missing', () => {
    expect(ebcToSrmOrNull(null)).toBeNull()
    expect(ebcToSrmOrNull(undefined)).toBeNull()
    expect(ebcToSrmOrNull(Number.NaN)).toBeNull()
    expect(srmToEbcOrNull(null)).toBeNull()
    expect(srmToEbcOrNull(undefined)).toBeNull()
    expect(ebcToSrmOrNull(19.7)).toBeCloseTo(10, 10)
    expect(srmToEbcOrNull(10)).toBeCloseTo(19.7, 10)
    // Zero is a colour (water), not a gap.
    expect(srmToEbcOrNull(0)).toBe(0)
  })
})

describe('storedColourToEbc', () => {
  it('shows a stored (SRM) colour on the EBC scale', () => {
    // A black IPA's recipe colour as Brewfather exports it, and a 150 EBC
    // caramel malt as the importer stores it.
    expect(storedColourToEbc(24.6)).toBeCloseTo(48.46, 2)
    expect(storedColourToEbc(76)).toBeCloseTo(149.72, 2)
    expect(STORED_MALT_COLOUR_UNIT).toBe('srm')
    expect(storedColourToEbc(null)).toBeNull()
    expect(storedColourToEbc(0)).toBe(0)
  })
})
