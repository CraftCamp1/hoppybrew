/** A page's own marks on the trend chart (`fermentationSeries/phaseMarks`). */
import { describe, expect, it } from 'vitest'
import { NO_PHASE_MARKS, phaseDateMs } from '@/composables/fermentationSeries/phaseMarks'

describe('phaseDateMs', () => {
  it('reads a date column as local midnight', () => {
    expect(phaseDateMs('2026-12-14')).toBe(new Date('2026-12-14T00:00:00').getTime())
  })

  it('reads a timestamp as given', () => {
    expect(phaseDateMs('2026-12-14T08:30:00Z')).toBe(Date.parse('2026-12-14T08:30:00Z'))
  })

  it('is null for nothing or something unreadable', () => {
    for (const value of [null, undefined, '', 'soon']) expect(phaseDateMs(value)).toBeNull()
  })

  it('has an empty set of marks for a page that adds none', () => {
    expect(NO_PHASE_MARKS).toEqual({ plotBands: [], plotLines: [] })
  })
})
