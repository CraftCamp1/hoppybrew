/**
 * The pieces the chart option builders share (lib/chartParts.ts): dash
 * patterns, bands and lines as ECharts marks, the tooltip's time and round
 * axis ends.
 */
import { describe, expect, it } from 'vitest'

import {
  alignedExtent,
  bandsToMarkArea,
  dashType,
  formatChartTime,
  linesToMarkLine,
  niceExtent,
} from '@/lib/chartParts'

describe('dashType', () => {
  it('is solid, or on-off lengths that grow with the line', () => {
    expect(dashType('solid', 3)).toBe('solid')
    expect(dashType('shortDash', 1)).toEqual([3, 1])
    expect(dashType('shortDash', 1.5)).toEqual([4.5, 1.5])
    expect(dashType('longDash', 2)).toEqual([16, 6])
    expect(dashType('dot', 1)).toEqual([1, 3])
    // A hairline is dashed as a 1 px line.
    expect(dashType('dash', 0.5)).toEqual([4, 3])
  })
})

describe('bands and lines as marks', () => {
  it('draws a band over the whole height, named, and never under the pointer', () => {
    const area = bandsToMarkArea([
      { id: 'step-0', from: 10, to: 20, color: 'rgba(0,0,0,0.1)', label: { text: 'Primary', color: '#64748b', fontSize: 10 } },
      { id: 'note-1', from: 30, to: 40, color: 'rgba(1,1,1,0.1)', borderColor: 'rgba(1,1,1,0.4)' },
    ]) as any
    expect(area.silent).toBe(true)
    expect(area.data[0]).toEqual([
      {
        id: 'step-0',
        name: 'Primary',
        xAxis: 10,
        itemStyle: { color: 'rgba(0,0,0,0.1)' },
        label: { show: true, position: 'insideTopLeft', distance: 4, color: '#64748b', fontSize: 10 },
      },
      { xAxis: 20 },
    ])
    expect(area.data[1][0].itemStyle).toEqual({ color: 'rgba(1,1,1,0.1)', borderColor: 'rgba(1,1,1,0.4)', borderWidth: 1 })
    expect(area.data[1][0].label).toEqual({ show: false })
  })

  it('draws a line without arrow heads, dashed as asked, with its label', () => {
    const line = linesToMarkLine([
      { id: 'now', value: 5, color: '#ef4444', width: 1, dash: 'dash', label: { text: 'now', color: '#ef4444', fontSize: 10 } },
    ]) as any
    expect(line).toMatchObject({ silent: true, symbol: ['none', 'none'] })
    expect(line.data[0]).toMatchObject({
      id: 'now',
      xAxis: 5,
      lineStyle: { color: '#ef4444', width: 1, type: [4, 3] },
      label: { show: true, formatter: 'now', color: '#ef4444', fontSize: 10 },
    })
  })
})

describe('formatChartTime', () => {
  it('says a time in the browser zone with the tooltip codes', () => {
    const t = new Date(2026, 11, 7, 18, 5).getTime()
    expect(formatChartTime('%e %b %Y, %H:%M', t)).toBe('7 Dec 2026, 18:05')
    expect(formatChartTime('%H:%M', t)).toBe('18:05')
    // Other text is left alone.
    expect(formatChartTime('at %H h', t)).toBe('at 18 h')
  })
})

describe('niceExtent', () => {
  it('rounds out to the next tick on both sides', () => {
    expect(niceExtent(1.0123, 1.0617)).toMatchObject({ min: 1.01, max: 1.07, interval: 0.01 })
    expect(niceExtent(15.7, 20.2)).toMatchObject({ min: 15, max: 21, interval: 1 })
    expect(niceExtent(0, 0.83)).toMatchObject({ min: 0, max: 1 })
  })

  it('gives a flat line a little room, and nothing without values', () => {
    const flat = niceExtent(1.012, 1.012)!
    expect(flat.min).toBeLessThan(1.012)
    expect(flat.max).toBeGreaterThan(1.012)
    expect(flat.max - flat.min).toBeLessThan(0.01)
    expect(niceExtent(0, 0)).toMatchObject({ min: -1, max: 1 })
    expect(niceExtent(Infinity, -Infinity)).toBeNull()
  })
})

describe('alignedExtent', () => {
  it('takes as many round steps as the first axis, so the ticks share its grid lines', () => {
    // Six gravity steps (1.010-1.070) and a target from 2 to 20 °C: 0-24 by 4.
    expect(alignedExtent(2, 20, 6)).toEqual({ min: 0, max: 24, interval: 4 })
    expect(alignedExtent(17.6, 18.8, 6)).toEqual({ min: 17.6, max: 18.8, interval: 0.2 })
    // A round start that leaves the top out takes the next step up.
    expect(alignedExtent(3.9, 4.4, 6)).toEqual({ min: 3.9, max: 4.5, interval: 0.1 })
  })

  it('is null without values', () => {
    expect(alignedExtent(Infinity, -Infinity, 6)).toBeNull()
    expect(alignedExtent(1, 2, 0)).toBeNull()
  })
})
