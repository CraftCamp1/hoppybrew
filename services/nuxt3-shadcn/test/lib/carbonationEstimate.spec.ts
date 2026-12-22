/**
 * The carbonation estimate in words (`lib/carbonationEstimate`): the header
 * line beside the keg glyph and what its popover explains. Every figure is
 * marked as an estimate.
 */
import { describe, expect, it } from 'vitest'
import {
  carbonationBasis,
  carbonationFill,
  carbonationHeadline,
  carbonationKegGroups,
  kegLitresText,
  sharedKegOutlook,
  timeAgo,
  type EstimateFormat,
} from '@/lib/carbonationEstimate'
import {
  BOTTLE_ESTIMATE,
  EQUAL_KEGS_ESTIMATE,
  KEGS_ESTIMATE,
  KEG_ESTIMATE,
  NO_RECORD_ESTIMATE,
  SHORT_ESTIMATE,
} from '../utils/carbonationEstimates'

const format: EstimateFormat = {
  date: (iso) => `<${iso.slice(0, 10)}>`,
  temperature: (c) => `${c} °C`,
  pressure: (psi) => `${psi} psi`,
}

describe('carbonationHeadline', () => {
  it('says how far it is and when it should be ready', () => {
    expect(carbonationHeadline(KEG_ESTIMATE, format)).toEqual({
      amount: '≈ 2.39 of 2.5 vol',
      percent: '95 %',
      outlook: 'ready ~<2026-12-22>',
      tone: 'progress',
    })
  })

  it('says where the keg settles instead of a date when that is short of the target', () => {
    const line = carbonationHeadline(SHORT_ESTIMATE, format)!
    expect(line.outlook).toBe('at 7.25 psi and 3 °C it settles at 2.0 vol, short of the target')
    expect(line.tone).toBe('warn')
  })

  it('flags a keg heading above the target', () => {
    const over = { ...KEG_ESTIMATE, outcome: 'over' as const, settles_at_volumes: 2.95, ready_at: null }
    const line = carbonationHeadline(over, format)!
    expect(line.outlook).toBe('at 11 psi and 3 °C it settles at 2.95 vol, above the target')
    expect(line.tone).toBe('warn')
  })

  it('says bottles are too cold to carbonate', () => {
    const cold = {
      ...BOTTLE_ESTIMATE,
      outcome: 'too_cold' as const,
      ready_at: null,
      conditions: { temperature_c: 8, pressure_psi: null, pressure_bar: null, source: 'reading' as const },
    }
    expect(carbonationHeadline(cold, format)!.outlook).toBe('at 8 °C the bottles are too cold to carbonate')
  })

  it('says since when a carbonated beer has been ready', () => {
    const line = carbonationHeadline(BOTTLE_ESTIMATE, format)!
    expect(line.amount).toBe('≈ 2.37 of 2.4 vol')
    expect(line.outlook).toBe('carbonated since ~<2026-12-14>')
    expect(line.tone).toBe('ready')
  })

  it('is nothing without an estimate', () => {
    expect(carbonationHeadline(NO_RECORD_ESTIMATE, format)).toBeNull()
    expect(carbonationHeadline(null, format)).toBeNull()
  })
})

describe('carbonationFill', () => {
  it('is the estimate as a share of the target, within 0 and 1', () => {
    expect(carbonationFill(KEG_ESTIMATE)).toBeCloseTo(2.386 / 2.5)
    expect(carbonationFill({ ...KEG_ESTIMATE, current_volumes: 3.1 })).toBe(1)
    expect(carbonationFill(NO_RECORD_ESTIMATE)).toBe(0)
    expect(carbonationFill(null)).toBe(0)
  })
})

describe('carbonationBasis', () => {
  it('explains where a keg starts, where it is heading and how fast', () => {
    const lines = carbonationBasis(KEG_ESTIMATE, format)
    expect(lines[0]).toBe(
      'Starts from 1.27 vol at packaging: what the beer held at 22.7 °C ' +
        "(the warmest fermentation reading of its last days) with 10 psi (the plan's pressure for that step). " +
        'Change it in Setup if you know better.'
    )
    expect(lines[1]).toContain('Kept at 11 psi and 3 °C (your latest reading), the beer settles at 2.51 vol')
    expect(lines[1]).toContain('every 3 days')
    expect(lines.at(-1)).toContain('an estimate, not a measurement')
  })

  it("says so when the start is the brewer's own figure", () => {
    const own = { ...KEG_ESTIMATE, start: { ...KEG_ESTIMATE.start!, source: 'override' as const, volumes: 1.6 } }
    expect(carbonationBasis(own, format)[0]).toBe('Starts from 1.6 vol at packaging, as entered in Setup.')
  })

  it('explains bottles by their priming sugar, with no pressure', () => {
    const lines = carbonationBasis(BOTTLE_ESTIMATE, format)
    expect(lines[0]).toContain('with no pressure on the fermenter')
    expect(lines[1]).toContain('priming sugar takes the bottles to 2.4 vol')
    expect(lines[1]).toContain('slower when colder')
    expect(lines.join(' ')).not.toContain('psi')
  })

  it('is empty without an estimate', () => {
    expect(carbonationBasis(NO_RECORD_ESTIMATE, format)).toEqual([])
  })
})

describe('the kegs, one by one', () => {
  it('writes what a set of kegs holds', () => {
    expect(kegLitresText([{ volume_l: 19 }, { volume_l: 19 }])).toBe('2 × 19 L')
    expect(kegLitresText([{ volume_l: 9.5 }])).toBe('9.5 L')
    expect(kegLitresText([{ volume_l: 30 }, { volume_l: 19 }, { volume_l: 30 }])).toBe('2 × 30 L + 19 L')
  })

  it('groups the kegs by fill level, each with its own figures and date', () => {
    const groups = carbonationKegGroups(KEGS_ESTIMATE, format)
    expect(groups.map((g) => [g.litres, g.amount, g.headline.percent, g.headline.outlook])).toEqual([
      ['2 × 19 L', '≈ 2.04 vol', '82 %', 'ready ~<2026-12-21>'],
      ['9.5 L', '≈ 2.33 vol', '93 %', 'ready ~<2026-12-18>'],
    ])
    expect(groups.map((g) => g.kegs.map((k) => k.position))).toEqual([[1, 2], [3]])
    // The glyphs fill by carbonation, not by how much beer is in the keg.
    expect(groups[0]!.fill).toBeCloseTo(2.04 / 2.5)
    expect(groups[1]!.fill).toBeCloseTo(2.33 / 2.5)
    expect(sharedKegOutlook(groups)).toBeNull()
  })

  it('says a keg that got there first is carbonated while the others are not', () => {
    const ahead = {
      ...KEGS_ESTIMATE,
      kegs: KEGS_ESTIMATE.kegs!.map((keg) =>
        keg.position === 3 ? { ...keg, outcome: 'ready' as const, current_volumes: 2.42, percent: 96.8 } : keg
      ),
    }
    const groups = carbonationKegGroups(ahead, format)
    expect(groups[1]!.headline).toMatchObject({ outlook: 'carbonated since ~<2026-12-18>', tone: 'ready' })
    expect(groups[0]!.headline.tone).toBe('progress')
  })

  it('puts equal kegs in one group', () => {
    const groups = carbonationKegGroups(EQUAL_KEGS_ESTIMATE, format)
    expect(groups).toHaveLength(1)
    expect(groups[0]!.litres).toBe('3 × 19 L')
  })

  it('says once what every keg has in common: where the regulator leaves them', () => {
    const short = {
      ...KEGS_ESTIMATE,
      ...{ settles_at_volumes: 2.0, outcome: 'short' as const, ready_at: null },
      conditions: SHORT_ESTIMATE.conditions,
      kegs: KEGS_ESTIMATE.kegs!.map((keg) => ({ ...keg, outcome: 'short' as const, ready_at: null })),
    }
    const groups = carbonationKegGroups(short, format)
    expect(sharedKegOutlook(groups)).toBe('at 7.25 psi and 3 °C it settles at 2.0 vol, short of the target')
  })

  it('has no groups for a record that does not list its kegs, or for bottles', () => {
    expect(carbonationKegGroups(KEG_ESTIMATE, format)).toEqual([])
    expect(carbonationKegGroups({ ...KEG_ESTIMATE, kegs: [], curves: [] }, format)).toEqual([])
    expect(carbonationKegGroups(BOTTLE_ESTIMATE, format)).toEqual([])
    expect(carbonationKegGroups(NO_RECORD_ESTIMATE, format)).toEqual([])
    expect(sharedKegOutlook([])).toBeNull()
  })

  it('explains that a keg with less in it is quicker', () => {
    const lines = carbonationBasis(KEGS_ESTIMATE, format)
    expect(lines[1]).toContain(
      'closing about two thirds of the gap every 3 days with 19 L in the keg and every 1.5 days with 9.5 L ' +
        '(left on gas, not shaken).'
    )
    expect(lines[2]).toBe(
      'The less beer in a keg, the sooner the gas is through it, so each keg has its own date. ' +
        'That scaling is a rule of thumb.'
    )
    expect(carbonationBasis(KEGS_ESTIMATE, format, 'cider')[2]).toContain('The less cider in a keg')
    // Equal kegs: one pace, and nothing to compare.
    const equal = carbonationBasis(EQUAL_KEGS_ESTIMATE, format)
    expect(equal[1]).toContain('every 3 days with 19 L in the keg (left on gas, not shaken).')
    expect(equal).toHaveLength(3)
    // No kegs listed: the sentence it always was.
    expect(carbonationBasis(KEG_ESTIMATE, format)[1]).toContain('(a full keg left on gas, not shaken).')
  })
})

describe('timeAgo', () => {
  const now = Date.parse('2026-12-21T12:00:00Z')
  it.each([
    [30e3, 'just now'],
    [25 * 60e3, '25 min ago'],
    [2 * 3600e3, '2 h ago'],
    [26 * 3600e3, '1 day ago'],
    [3 * 86400e3, '3 days ago'],
  ])('%d ms back reads "%s"', (back, text) => {
    expect(timeAgo(now - back, now)).toBe(text)
  })

  it('says nothing for a time still ahead', () => {
    expect(timeAgo(now + 3600e3, now)).toBe('')
  })
})
