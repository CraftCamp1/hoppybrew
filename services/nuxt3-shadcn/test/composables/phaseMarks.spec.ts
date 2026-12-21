/** Where conditioning began, as chart scenery (`fermentationSeries/phaseMarks`). */
import { describe, expect, it } from 'vitest'
import { conditioningMarks, phaseDateMs } from '@/composables/fermentationSeries/phaseMarks'

const NOW = new Date('2026-12-21T12:00:00').getTime()

describe('conditioningMarks', () => {
  it('shades from the start date (local midnight) to now, labelled', () => {
    const marks = conditioningMarks({ conditioningStart: '2026-12-14' }, { now: NOW })
    expect(marks.plotBands).toHaveLength(1)
    expect(marks.plotBands[0]).toMatchObject({
      id: 'phase-conditioning',
      from: new Date('2026-12-14T00:00:00').getTime(),
      to: NOW,
      label: { text: 'Conditioning' },
    })
    expect(marks.plotLines).toEqual([])
  })

  it('adds a line where it was packaged', () => {
    const marks = conditioningMarks(
      { conditioningStart: '2026-12-14', packagedOn: '2026-12-16' },
      { now: NOW }
    )
    expect(marks.plotLines).toHaveLength(1)
    expect(marks.plotLines[0]).toMatchObject({ id: 'phase-packaged', label: { text: 'Packaged' } })
  })

  it('draws nothing without a start, for an unreadable one, or one still ahead', () => {
    for (const start of [null, undefined, '', 'soon', '2026-12-30']) {
      expect(conditioningMarks({ conditioningStart: start }, { now: NOW }).plotBands).toEqual([])
    }
  })

  it('reads a timestamp as given', () => {
    expect(phaseDateMs('2026-12-14T08:30:00Z')).toBe(Date.parse('2026-12-14T08:30:00Z'))
  })
})
