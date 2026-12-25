/**
 * Timeline notes on the fermentation chart (0076): what `annotationOverlay`
 * and `withAnnotations` add to the chart options, the notes list's filter, and
 * the datetime-local conversion the note dialog uses.
 */
import { PALETTE } from '@/lib/palette'
import { describe, expect, it, vi } from 'vitest'

import {
  annotationColor,
  annotationOverlay,
  deviceIdOfSeries,
  filterAnnotations,
  fromLocalInput,
  NEUTRAL_NOTE_COLOR,
  noteTooltipHtml,
  notesAt,
  MARKER_LEAD_MS,
  seriesExtent,
  tint,
  toLocalInput,
  withAnnotations,
  type BatchAnnotation,
} from '@/composables/batchAnnotations'
import { SOURCE_COLORS, type ReadingSource } from '@/composables/useFermentationSeries'
import { bandsOf, fakeChart, linesOf, plotClick } from './chartOptionReaders'

const T0 = Date.parse('2026-12-07T17:45:00Z')
const HOUR = 3600 * 1000

const source = (deviceId: number | null, times: number[]): ReadingSource => ({
  key: deviceId == null ? 'manual' : `device-${deviceId}`,
  deviceId,
  name: deviceId == null ? 'Manual' : `iSpindel ${deviceId}`,
  points: times.map((time) => ({
    time,
    gravity: 1.05,
    temperature: 18,
    ph: null as number | null,
    pressure: null as number | null,
    abv: null as number | null,
    attenuation: null as number | null,
    readingId: null as number | null,
  })),
})

const SOURCES = [source(1, [T0, T0 + 4 * HOUR]), source(2, [T0, T0 + 4 * HOUR])]

const note = (over: Partial<BatchAnnotation>): BatchAnnotation => ({
  id: 1,
  batch_id: 34,
  starts_at: new Date(T0 + HOUR).toISOString(),
  ends_at: null,
  device_id: null,
  device_name: null,
  kind: 'observation',
  title: 'Note',
  body: null,
  source: 'user',
  system_key: null,
  ...over,
})

describe('annotationColor', () => {
  it("is the fermenter's chart colour, and neutral for the whole batch", () => {
    expect(annotationColor({ device_id: 1 }, SOURCES)).toBe(SOURCE_COLORS.light.devices[0])
    expect(annotationColor({ device_id: 2 }, SOURCES)).toBe(SOURCE_COLORS.light.devices[1])
    expect(annotationColor({ device_id: 2 }, SOURCES, true)).toBe(SOURCE_COLORS.dark.devices[1])
    expect(annotationColor({ device_id: null }, SOURCES)).toBe(NEUTRAL_NOTE_COLOR.light)
    expect(annotationColor({ device_id: null }, SOURCES, true)).toBe(NEUTRAL_NOTE_COLOR.dark)
  })

  it('is neutral for a fermenter with nothing on the chart', () => {
    expect(annotationColor({ device_id: 9 }, SOURCES)).toBe(NEUTRAL_NOTE_COLOR.light)
  })

  it('tints a hex colour for a band', () => {
    expect(tint('#257de0', 0.1)).toBe('rgba(37, 125, 224, 0.1)')
  })
})

describe('annotationOverlay', () => {
  const heatBelt = note({ id: 7, device_id: 1, title: 'Heat belt on', kind: 'setup', body: 'A at 17.4' })
  const lifted = note({
    id: 8,
    device_id: 2,
    title: 'iSpindel lifted out',
    starts_at: new Date(T0 + 2 * HOUR).toISOString(),
    ends_at: new Date(T0 + 2.5 * HOUR).toISOString(),
  })
  const pitched = note({ id: 9, title: 'Pitched', kind: 'auto', source: 'system', starts_at: new Date(T0).toISOString() })

  it('draws a moment as a dotted line and a window as a band, in the fermenter colour', () => {
    const overlay = annotationOverlay([heatBelt, lifted, pitched], SOURCES)
    expect(overlay.plotLines.map((l) => l.id)).toEqual(['note-7', 'note-9'])
    expect(overlay.plotLines[0]).toMatchObject({
      value: T0 + HOUR,
      color: SOURCE_COLORS.light.devices[0],
      dash: 'dot',
    })
    expect(overlay.plotLines[1].color).toBe(NEUTRAL_NOTE_COLOR.light)
    expect(overlay.plotBands).toHaveLength(1)
    expect(overlay.plotBands[0]).toMatchObject({ id: 'note-8', from: T0 + 2 * HOUR, to: T0 + 2.5 * HOUR })
    expect(overlay.plotBands[0].color).toBe(tint(SOURCE_COLORS.light.devices[1], 0.1))
  })

  it('puts one marker per note on the time axis, carrying what the tooltip shows', () => {
    const overlay = annotationOverlay([heatBelt, lifted], SOURCES)
    expect(overlay.markers).toHaveLength(2)
    expect(overlay.markers[0]).toMatchObject({
      value: [T0 + HOUR, 0],
      x: T0 + HOUR,
      y: 0,
      noteId: 7,
      color: SOURCE_COLORS.light.devices[0],
      title: 'Heat belt on',
      body: 'A at 17.4',
      kind: 'setup',
      itemStyle: { color: SOURCE_COLORS.light.devices[0], borderColor: PALETTE.light.card },
    })
    expect(overlay.markers[1].ends).toBe(T0 + 2.5 * HOUR)
  })

  it("leaves out a hidden fermenter's notes, never the whole-batch ones", () => {
    const overlay = annotationOverlay([heatBelt, lifted, pitched], SOURCES, { hiddenSources: ['device-1'] })
    expect(overlay.markers.map((m) => m.noteId)).toEqual([8, 9])
  })


  it('names the notes at a time: a window that holds it, a moment within 30 minutes', () => {
    const overlay = annotationOverlay([heatBelt, lifted], SOURCES)
    expect(notesAt(overlay, T0 + HOUR + 20 * 60 * 1000).map((n) => n.title)).toEqual(['Heat belt on'])
    expect(notesAt(overlay, T0 + 2.25 * HOUR).map((n) => n.title)).toEqual(['iSpindel lifted out'])
    expect(notesAt(overlay, T0 + 3.5 * HOUR)).toEqual([])
  })
})

describe('withAnnotations', () => {
  const baseClick = vi.fn((event: any) => event.item?.seriesId === 'gravity:device-1')
  const base = () => ({
    xAxis: { type: 'time' },
    yAxis: [{ id: 'gravity-axis' }, { id: 'temperature-axis' }, { id: 'pressure-axis' }],
    tooltip: { trigger: 'axis', formatter: vi.fn(() => 'READINGS') },
    series: [
      { id: 'gravity:device-1', name: 'Gravity', data: [] as unknown[] },
      {
        id: 'marks',
        data: [],
        markLine: { silent: true, data: [{ id: 'now', xAxis: T0 }] },
        markArea: { silent: true, data: [[{ id: 'step-0', xAxis: T0 }, { xAxis: T0 + HOUR }]] },
      },
    ],
    handlers: { click: baseClick, select: vi.fn() },
  })
  const overlay = () =>
    annotationOverlay(
      [
        note({ id: 7, device_id: 1, title: 'Heat belt on' }),
        note({ id: 8, title: 'Dry hop', starts_at: new Date(T0 + 2 * HOUR).toISOString(), ends_at: new Date(T0 + 3 * HOUR).toISOString() }),
      ],
      SOURCES
    )

  it('adds the lines and bands after the plan’s, a hidden axis and a marker series', () => {
    const options = withAnnotations(base(), overlay())
    expect(linesOf(options).map((l: any) => l.id)).toEqual(['now', 'note-7'])
    expect(bandsOf(options).map((b: any) => b.id)).toEqual(['step-0', 'note-8'])
    // A moment is a dotted line in its fermenter's colour.
    expect(linesOf(options)[1].lineStyle).toMatchObject({ color: SOURCE_COLORS.light.devices[0], type: [1, 3] })
    expect(options.yAxis).toHaveLength(4)
    expect(options.yAxis[3]).toMatchObject({ id: 'notes-axis', show: false, min: 0, max: 1 })
    const notes = options.series.find((s: any) => s.id === 'notes')
    expect(notes).toMatchObject({ type: 'scatter', yAxisId: 'notes-axis', symbol: 'triangle' })
    expect(notes.data.map((p: any) => p.noteId)).toEqual([7, 8])
    // Between the readings and the scenery, never in the legend's list.
    expect(options.series.map((s: any) => s.id)).toEqual(['gravity:device-1', 'notes', 'marks'])
  })

  it("draws markers only within the chart's data, a few hours' lead and up to now", () => {
    // Batch 34: pitched at 17:45, first reading 17:47 -- the pitch marker shows.
    const pitchedEarly = note({ id: 1, starts_at: new Date(T0 - 2 * 60 * 1000).toISOString() })
    const brewDay = note({ id: 2, starts_at: new Date(T0 - 30 * HOUR).toISOString() })
    // On the plan's target line, days ahead: inside the axis, so drawn.
    const planned = note({ id: 3, starts_at: new Date(T0 + 72 * HOUR).toISOString() })
    const options = withAnnotations(
      {
        ...base(),
        series: [
          { id: 'gravity:device-1', data: [[T0 + 2 * 60 * 1000, 1.05, 11], [T0 + HOUR, 1.049, 12]] },
          { id: 'target-temperature', data: [[T0, 18], [T0 + 96 * HOUR, 18]] },
          { id: 'marks', data: [] },
        ],
      },
      annotationOverlay([pitchedEarly, brewDay, planned], SOURCES)
    )
    const notes = options.series.find((s: any) => s.id === 'notes')
    expect(notes.data.map((p: any) => p.noteId)).toEqual([1, 3])
    // A line never stretches the axis, so brew day's is still there.
    expect(linesOf(options).map((l: any) => l.id)).toContain('note-2')
  })

  it('a note just after the last reading is still drawn', () => {
    const now = Date.now()
    const extent = seriesExtent([{ data: [[now - 2 * HOUR, 1], [now - HOUR, 1]] }], now)
    expect(extent).toEqual({ min: now - 2 * HOUR - MARKER_LEAD_MS, max: now })
    expect(seriesExtent([{ data: [{ value: [now - HOUR, 1] }] }], now)?.min).toBe(now - HOUR - MARKER_LEAD_MS)
    expect(seriesExtent([{ data: [] }])).toBeNull()
  })

  it('adds nothing with no notes, and leaves the tooltip alone', () => {
    const b = base()
    const options = withAnnotations(b, annotationOverlay([], SOURCES))
    expect(options.series).toHaveLength(2)
    expect(options.yAxis).toHaveLength(3)
    expect(options.tooltip).toBe(b.tooltip)
    expect(linesOf(options)).toHaveLength(1)
  })

  it("shows a note's own tooltip on its marker, and names notes under the readings", () => {
    const options = withAnnotations(base(), overlay())
    const marker = options.series.find((s: any) => s.id === 'notes').data[0]
    const chart = fakeChart()

    // The pointer on the marker: its own text, at once.
    options.handlers.hover({ seriesId: 'notes', data: marker, x: 120, y: 300 }, chart)
    expect(chart.calls.dispatchAction).toEqual([{ type: 'hideTip' }, { type: 'showTip', x: 120, y: 300 }])
    const own = options.tooltip.formatter([{ axisValue: T0 + HOUR }])
    expect(own).toContain('<b>Heat belt on</b>')
    expect(own).not.toContain('READINGS')

    // Off it again: the readings, with the notes near the hovered time.
    options.handlers.hover(null, chart)
    const near = options.tooltip.formatter([{ axisValue: T0 + HOUR + 60 * 1000 }])
    expect(near).toContain('READINGS')
    expect(near).toContain('<b>Heat belt on</b>')

    const far = options.tooltip.formatter([{ axisValue: T0 + 10 * HOUR }])
    expect(far).toBe('READINGS')
  })

  it('escapes what the brewer typed', () => {
    expect(noteTooltipHtml({ value: [T0, 0], title: '<script>', body: 'a & b', kind: 'problem' })).toContain(
      '&lt;script&gt;'
    )
  })

  it('a click on the chart gives the time and the nearest fermenter, keeping the other handlers', () => {
    const onChartClick = vi.fn()
    const b = base()
    const options = withAnnotations(b, overlay(), { onChartClick })
    expect(options.handlers.select).toBe(b.handlers.select)
    options.handlers.click(
      plotClick({ time: T0 + 1.4 * HOUR, chartX: 120, chartY: 80, nearestSeriesId: 'temperature:device-2' }),
      fakeChart()
    )
    expect(onChartClick).toHaveBeenCalledWith({ time: T0 + 1.4 * HOUR, deviceId: 2, chartX: 120, chartY: 80 })

    options.handlers.click(plotClick({ time: T0, chartX: 1, chartY: 1 }), fakeChart())
    expect(onChartClick).toHaveBeenLastCalledWith({ time: T0, deviceId: null, chartX: 1, chartY: 1 })

    // A reading's point is the reading's, not a new note.
    onChartClick.mockClear()
    options.handlers.click(plotClick({ item: { seriesId: 'gravity:device-1', data: [T0, 1.05, 11] } }), fakeChart())
    expect(baseClick).toHaveBeenLastCalledWith(expect.objectContaining({ item: expect.anything() }), expect.anything())
    expect(onChartClick).not.toHaveBeenCalled()
  })

  it('a click on a marker opens that note', () => {
    const onNoteClick = vi.fn()
    const onChartClick = vi.fn()
    const options = withAnnotations(base(), overlay(), { onNoteClick, onChartClick })
    const marker = options.series.find((s: any) => s.id === 'notes').data[1]
    options.handlers.click(plotClick({ item: { seriesId: 'notes', data: marker } }), fakeChart())
    expect(onNoteClick).toHaveBeenCalledWith(8)
    expect(onChartClick).not.toHaveBeenCalled()
  })
})

describe('deviceIdOfSeries', () => {
  it("reads a fermenter's series id, and nothing else", () => {
    expect(deviceIdOfSeries('gravity:device-12')).toBe(12)
    expect(deviceIdOfSeries('ph:manual')).toBeNull()
    expect(deviceIdOfSeries('target-temperature')).toBeNull()
    expect(deviceIdOfSeries(undefined)).toBeNull()
  })
})

describe('filterAnnotations', () => {
  const notes = [
    note({ id: 1, device_id: 1, kind: 'setup' }),
    note({ id: 2, device_id: 2, kind: 'problem' }),
    note({ id: 3, device_id: null, kind: 'auto' }),
  ]
  const ids = (fermenter: string, kind: any = 'all') =>
    filterAnnotations(notes, { fermenter, kind }).map((n) => n.id)

  it('by fermenter, whole batch, and kind', () => {
    expect(ids('all')).toEqual([1, 2, 3])
    expect(ids('device-2')).toEqual([2])
    expect(ids('batch')).toEqual([3])
    expect(ids('all', 'setup')).toEqual([1])
    expect(ids('device-1', 'problem')).toEqual([])
  })
})

describe('datetime-local', () => {
  it('round-trips through local time', () => {
    const local = toLocalInput(T0)
    expect(local).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
    expect(fromLocalInput(local)).toBe(new Date(T0).toISOString())
    expect(toLocalInput(null)).toBe('')
    expect(fromLocalInput('')).toBeNull()
  })
})
