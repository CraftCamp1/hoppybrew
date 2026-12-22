/**
 * The conditioning page's rules: which carbonation section its Setup view
 * shows, how the packaging reads, when to test a bottle, and the day count.
 */
import { describe, it, expect } from 'vitest'
import {
  bottleTestDate,
  conditioningGuide,
  daysUntil,
  kegsText,
  packagedIntoText,
  conditioningDay,
  conditioningMethod,
  conditioningStartDay,
} from '@/lib/conditioningPage'

describe('conditioningGuide', () => {
  it('asks how it was packaged when nothing is recorded', () => {
    expect(conditioningGuide({ status: 'conditioning' } as any)).toBe('prompt')
    expect(conditioningGuide({ status: 'packaging' } as any)).toBe('prompt')
  })

  it('follows the record: the keg guide, or the bottle card', () => {
    const packaged = { status: 'conditioning', packaging_date: '2026-12-01' }
    expect(conditioningGuide({ ...packaged, package_type: 'keg', carbonation_method: 'forced' } as any)).toBe('keg')
    expect(conditioningGuide({ ...packaged, package_type: 'keg' } as any)).toBe('keg')
    expect(conditioningGuide({ ...packaged, package_type: 'bottles' } as any)).toBe('bottles')
    expect(conditioningGuide({ ...packaged, package_type: 'keg', carbonation_method: 'priming' } as any)).toBe('bottles')
    // A still beer in a keg: nothing to carbonate, nothing to test.
    expect(conditioningGuide({ ...packaged, package_type: 'keg', carbonation_method: 'none' } as any)).toBeNull()
  })

  it('shows nothing for a batch that is not conditioning now', () => {
    for (const status of ['fermenting', 'complete', 'archived']) {
      expect(conditioningGuide({ status, packaging_date: '2026-12-01', package_type: 'keg' } as any)).toBeNull()
    }
  })
})

describe('packagedIntoText', () => {
  it('names the kegs or bottles and the volume', () => {
    expect(packagedIntoText({ package_type: 'keg', packaged_volume_l: 19 } as any)).toBe('Kegs, 19 L')
    expect(packagedIntoText({ package_type: 'both', packaged_volume_l: null } as any)).toBe('Kegs and bottles')
    expect(packagedIntoText({ package_type: 'bottles', packaged_volume_l: 18.46 } as any)).toBe('Bottles, 18.5 L')
    expect(packagedIntoText({ package_type: null } as any)).toBeNull()
  })

  it('counts the kegs when the record lists them', () => {
    const kegs = [
      { size_l: 19, volume_l: 19 },
      { size_l: 19, volume_l: 19 },
      { size_l: 19, volume_l: 9.5 },
    ]
    expect(packagedIntoText({ package_type: 'keg', packaged_volume_l: 47.5, kegs } as any)).toBe('3 kegs, 47.5 L')
    expect(packagedIntoText({ package_type: 'keg', packaged_volume_l: 19, kegs: kegs.slice(0, 1) } as any)).toBe('1 keg, 19 L')
    expect(packagedIntoText({ package_type: 'both', packaged_volume_l: 52, kegs } as any)).toBe('3 kegs and bottles, 52 L')
    expect(packagedIntoText({ package_type: 'keg', packaged_volume_l: 19, kegs: [] } as any)).toBe('Kegs, 19 L')
  })
})

describe('kegsText', () => {
  it('lists the kegs on one line, saying the size of one that is not full', () => {
    expect(
      kegsText({
        package_type: 'keg',
        kegs: [
          { size_l: 19, volume_l: 19 },
          { size_l: 19, volume_l: 19 },
          { size_l: 19, volume_l: 9.5 },
          { label: 'Small keg', size_l: 9.5, volume_l: 6 },
        ],
      } as any)
    ).toBe('2 × 19 L, 9.5 L in a 19 L keg, Small keg: 6 L in a 9.5 L keg')
  })

  it('is nothing for a record that lists none', () => {
    expect(kegsText({ package_type: 'keg', kegs: [] } as any)).toBeNull()
    expect(kegsText({ package_type: 'keg' } as any)).toBeNull()
    expect(kegsText(null)).toBeNull()
  })
})

describe('bottleTestDate', () => {
  it('is the ready date, else two weeks after bottling, else nothing', () => {
    expect(bottleTestDate({ ready_to_drink_date: '2026-12-30', packaging_date: '2026-12-01' } as any)).toBe('2026-12-30')
    expect(bottleTestDate({ packaging_date: '2026-12-25' } as any)).toBe('2027-01-08')
    expect(bottleTestDate({} as any)).toBeNull()
  })
})

describe('daysUntil', () => {
  const today = new Date('2026-12-21T10:00:00')

  it('counts whole days ahead, and nothing for today or the past', () => {
    expect(daysUntil('2026-12-24', today)).toBe(3)
    expect(daysUntil('2026-12-21', today)).toBeNull()
    expect(daysUntil('2026-12-01', today)).toBeNull()
    expect(daysUntil(null, today)).toBeNull()
  })
})

describe('conditioningStartDay', () => {
  it('is the recorded start, else the packaging date, else nothing', () => {
    expect(conditioningStartDay({ conditioning_start_date: '2026-12-14', packaging_date: '2026-12-16' })).toBe('2026-12-14')
    expect(conditioningStartDay({ packaging_date: '2026-12-16T00:00:00' })).toBe('2026-12-16')
    expect(conditioningStartDay({})).toBeNull()
    expect(conditioningStartDay(null)).toBeNull()
  })
})

describe('conditioningDay', () => {
  const today = new Date('2026-12-21T15:00:00')

  it('counts the day the beer went in as day 1', () => {
    expect(conditioningDay({ conditioning_start_date: '2026-12-21' }, today)).toBe(1)
    expect(conditioningDay({ conditioning_start_date: '2026-12-14' }, today)).toBe(8)
  })

  it('counts from the packaging date when no start is recorded', () => {
    expect(conditioningDay({ packaging_date: '2026-12-20' }, today)).toBe(2)
  })

  it('is nothing without a date, or for one still ahead', () => {
    expect(conditioningDay({}, today)).toBeNull()
    expect(conditioningDay({ conditioning_start_date: '2026-12-24' }, today)).toBeNull()
    expect(conditioningDay({ conditioning_start_date: 'soon' }, today)).toBeNull()
  })
})

describe('conditioningMethod', () => {
  it('is nothing without a packaging record', () => {
    expect(conditioningMethod({ package_type: 'keg' })).toBeNull()
    expect(conditioningMethod(null)).toBeNull()
  })

  it('is bottles for a bottled or primed beer, kegs otherwise', () => {
    const packaged = { packaging_date: '2026-12-14' }
    expect(conditioningMethod({ ...packaged, package_type: 'bottles' })).toBe('bottles')
    expect(conditioningMethod({ ...packaged, package_type: 'keg', carbonation_method: 'priming' })).toBe('bottles')
    expect(conditioningMethod({ ...packaged, package_type: 'keg', carbonation_method: 'forced' })).toBe('keg')
    expect(conditioningMethod({ ...packaged, package_type: 'both' })).toBe('keg')
  })
})
