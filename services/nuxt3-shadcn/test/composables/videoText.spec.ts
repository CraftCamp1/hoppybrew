/**
 * Chapters, safe description segments and the formatters (#560).
 */
import { describe, expect, it } from 'vitest'
import {
  describeSegments,
  formatDuration,
  formatTotalDuration,
  formatViews,
  parseChapters,
  parseTimestamp,
} from '@/composables/videoText'

describe('parseTimestamp', () => {
  it.each([
    ['0:00', 0],
    ['1:30', 90],
    ['14:05', 845],
    ['1:02:03', 3723],
    ['1:75', Number.NaN],
    ['abc', Number.NaN],
    ['1:2:3:4', Number.NaN],
  ])('%s -> %s', (text, seconds) => {
    expect(parseTimestamp(text)).toEqual(seconds)
  })
})

describe('parseChapters', () => {
  it('reads the usual YouTube chapter list', () => {
    const description = [
      'How mash pH works.',
      '',
      '0:00 Intro',
      '1:30 - Why pH matters',
      '(10:02) Adjusting with lactic acid',
      '1:02:03 | Wrap up',
      '',
      'Kit: https://example.com/kit',
    ].join('\n')
    expect(parseChapters(description)).toEqual([
      { seconds: 0, time: '0:00', label: 'Intro' },
      { seconds: 90, time: '1:30', label: 'Why pH matters' },
      { seconds: 602, time: '10:02', label: 'Adjusting with lactic acid' },
      { seconds: 3723, time: '1:02:03', label: 'Wrap up' },
    ])
  })

  it('needs at least two, ascending', () => {
    expect(parseChapters('0:00 Only one')).toEqual([])
    expect(parseChapters('0:00 Intro\n5:00 Middle\n2:00 Back again\n9:00 Later')).toEqual([
      { seconds: 0, time: '0:00', label: 'Intro' },
      { seconds: 300, time: '5:00', label: 'Middle' },
    ])
  })

  it('ignores a timestamp in the middle of a sentence and empty labels', () => {
    expect(parseChapters('Skip to 3:00 for the good bit\n0:00\n1:00')).toEqual([])
    expect(parseChapters(null)).toEqual([])
  })
})

describe('describeSegments', () => {
  it('splits text, links and timestamps', () => {
    expect(describeSegments('See https://example.com/kit, then 3:15.')).toEqual([
      { kind: 'text', text: 'See ' },
      { kind: 'link', text: 'https://example.com/kit', href: 'https://example.com/kit' },
      { kind: 'text', text: ', then ' },
      { kind: 'time', text: '3:15', seconds: 195 },
      { kind: 'text', text: '.' },
    ])
  })

  it('never makes a link of anything but http(s)', () => {
    const segments = describeSegments('javascript:alert(1) data:text/html,<b>x</b> ftp://host/file')
    expect(segments.every((segment) => segment.kind === 'text')).toBe(true)
  })

  it('keeps markup as text, to be rendered as text', () => {
    const segments = describeSegments('<img src=x onerror=alert(1)> http://a.example/"onmouseover="x')
    expect(segments[0]).toEqual({ kind: 'text', text: '<img src=x onerror=alert(1)> ' })
    // The quote ends the URL: an attribute cannot be smuggled through it.
    expect(segments[1]).toEqual({ kind: 'link', text: 'http://a.example/', href: 'http://a.example/' })
  })

  it('does not take times out of longer numbers', () => {
    expect(describeSegments('Version 1:2:3:4 and 10:30:99').every((s) => s.kind === 'text')).toBe(true)
  })

  it('handles empty input', () => {
    expect(describeSegments('')).toEqual([])
    expect(describeSegments(null)).toEqual([])
  })
})

describe('formatters', () => {
  it('formats a duration like YouTube', () => {
    expect(formatDuration(845)).toBe('14:05')
    expect(formatDuration(3723)).toBe('1:02:03')
    expect(formatDuration(59)).toBe('0:59')
    expect(formatDuration(null)).toBe('')
  })

  it('formats a section total', () => {
    expect(formatTotalDuration(2700)).toBe('45 min')
    expect(formatTotalDuration(11520)).toBe('3 h 12 min')
    expect(formatTotalDuration(7200)).toBe('2 h')
    expect(formatTotalDuration(0)).toBe('0 min')
  })

  it('formats views compactly', () => {
    expect(formatViews(1)).toBe('1 view')
    expect(formatViews(999)).toBe('999 views')
    expect(formatViews(52300)).toBe('52.3K views')
    expect(formatViews(null)).toBe('')
  })
})
