/**
 * The fermentation tracker's plain helpers (#66): moved out of
 * FermentationTracker.vue unchanged, pinned here on their own.
 */
import { PALETTE } from '@/lib/palette'
import { describe, expect, it } from 'vitest'

import { toLocalInput } from '@/composables/batchAnnotations'
import {
  chartTheme,
  conditioningMetricToggles,
  deviceIcon,
  deviceIsLate,
  deviceStatusLabel,
  emptyReadingForm,
  fixedOrDash,
  lateAfterMs,
  METRIC_TOGGLES,
  readingFormFrom,
  readingPayload,
  readingSummaryRows,
  sourceNameOf,
  swatchColor,
  swatchDash,
  toggleIn,
} from '@/composables/fermentationTracker'
import { METRIC_COLORS, METRIC_COLORS_DARK, TARGET_COLORS } from '@/composables/useFermentationSeries'

const NOW = Date.parse('2026-12-10T18:00:00Z')

describe('the devices feeding a batch', () => {
  it('gives a Tilt the Bluetooth glyph and everything else Wi-Fi', () => {
    expect(deviceIcon({ device_type: 'tilt' })).toBe('mdi:bluetooth')
    expect(deviceIcon({ device_type: 'ispindel' })).toBe('mdi:wifi')
    expect(deviceIcon(null)).toBe('mdi:wifi')
  })

  it("calls a device late after the server's quiet_after_seconds (#563)", () => {
    // An iSpindel reporting every 15 min: the API says 45 min.
    expect(lateAfterMs({ quiet_after_seconds: 2700 })).toBe(2_700_000)
    const device = { quiet_after_seconds: 600 }
    expect(deviceIsLate({ ...device, last_seen_at: new Date(NOW - 599_000).toISOString() }, NOW)).toBe(false)
    expect(deviceIsLate({ ...device, last_seen_at: new Date(NOW - 601_000).toISOString() }, NOW)).toBe(true)
    expect(deviceIsLate({ last_seen_at: null }, NOW)).toBe(true)
    expect(deviceIsLate({ last_seen_at: 'not a date' }, NOW)).toBe(true)
  })

  it('does not call an hourly device late between its reports (#563)', () => {
    // Set to report every hour: the API answers three hours.
    const hourly = { quiet_after_seconds: 3 * 3600 }
    const fiftyMinutesAgo = new Date(NOW - 50 * 60_000).toISOString()
    const twoHoursAgo = new Date(NOW - 2 * 3600_000).toISOString()
    expect(deviceIsLate({ ...hourly, last_seen_at: fiftyMinutesAgo }, NOW)).toBe(false)
    expect(deviceIsLate({ ...hourly, last_seen_at: twoHoursAgo }, NOW)).toBe(false)
    expect(deviceIsLate({ ...hourly, last_seen_at: new Date(NOW - 4 * 3600_000).toISOString() }, NOW)).toBe(true)
  })

  it('waits an hour when the API has not said, like the dashboard and the ntfy alert', () => {
    expect(lateAfterMs({})).toBe(3600 * 1000)
    expect(lateAfterMs(null)).toBe(3600 * 1000)
    expect(lateAfterMs({ quiet_after_seconds: 0 })).toBe(3600 * 1000)
    // The old key is not read any more: nothing ever wrote it.
    expect(lateAfterMs({ configuration: { update_interval: 60 } })).toBe(3600 * 1000)
  })

  it('says when the device last reported', () => {
    expect(deviceStatusLabel({ last_seen_at: null }, NOW)).toBe('has not reported yet')
    expect(deviceStatusLabel({ last_seen_at: 'garbage' }, NOW)).toBe('has not reported yet')
    expect(deviceStatusLabel({ last_seen_at: new Date(NOW - 10_000).toISOString() }, NOW)).toBe(
      'last reported just now'
    )
    expect(deviceStatusLabel({ last_seen_at: new Date(NOW - 5 * 60_000).toISOString() }, NOW)).toBe(
      'last reported 5 min ago'
    )
    const late = deviceStatusLabel(
      { quiet_after_seconds: 2700, last_seen_at: new Date(NOW - 50 * 60_000).toISOString() },
      NOW
    )
    expect(late).toBe('last reported 50 min ago -- longer ago than expected')
  })
})

describe('the chart toolbar', () => {
  it('lists the six switches in their order', () => {
    expect(METRIC_TOGGLES.map((t) => t.key)).toEqual([
      'gravity',
      'temperature',
      'ph',
      'pressure',
      'target',
      'notes',
    ])
  })

  it('lists what a keg has on the conditioning page, and no pressure for bottles', () => {
    expect(conditioningMetricToggles(true).map((t) => t.key)).toEqual([
      'temperature',
      'pressure',
      'carbonation',
      'target',
      'notes',
    ])
    expect(conditioningMetricToggles(false).map((t) => t.key)).toEqual([
      'temperature',
      'carbonation',
      'target',
      'notes',
    ])
  })

  it("gives the carbonation estimate a colour of its own, whatever the fermenters", () => {
    expect(swatchColor('carbonation', false)).toBe(METRIC_COLORS.ph)
    expect(swatchColor('carbonation', true)).toBe(METRIC_COLORS.ph)
  })

  it("colours a swatch with the metric's colour only when there is one fermenter", () => {
    expect(swatchColor('gravity', false)).toBe(METRIC_COLORS.gravity)
    expect(swatchColor('gravity', true)).toBe('currentColor')
    expect(swatchColor('target', true)).toBe(TARGET_COLORS.temperature)
    // In the dark theme the lines have the dark colours, and so do the swatches.
    expect(swatchColor('gravity', false, true)).toBe(METRIC_COLORS_DARK.gravity)
    expect(swatchColor('notes', false)).toBe('currentColor')
  })

  it('dashes temperature short and the target long', () => {
    expect(swatchDash('temperature')).toBe('3 2')
    expect(swatchDash('target')).toBe('6 3')
    expect(swatchDash('gravity')).toBeUndefined()
  })

  it('toggles an entry in or out of a list without changing the original', () => {
    const list = ['ph']
    expect(toggleIn(list, 'ph')).toEqual([])
    expect(toggleIn(list, 'notes')).toEqual(['ph', 'notes'])
    expect(list).toEqual(['ph'])
  })

  it('themes the chart for light and dark, on the card either way (#695)', () => {
    // No background of its own: the card shows through, white or dark.
    expect(chartTheme(false).chart.backgroundColor).toBe('transparent')
    expect(chartTheme(true).chart.backgroundColor).toBe('transparent')
    expect(chartTheme(true).legend.textStyle.color).toBe(PALETTE.dark.foreground)
    expect(chartTheme(false).yAxis.axisLabel.color).toBe(PALETTE.light.mutedForeground)
    expect(chartTheme(true).yAxis.splitLine.lineStyle.color).toBe(PALETTE.dark.border)
    expect(chartTheme(true).slider).toMatchObject({ borderColor: PALETTE.dark.border })
    expect(chartTheme(false).slider).toMatchObject({ borderColor: PALETTE.light.border })
    expect(chartTheme(false).tooltip).toMatchObject({ backgroundColor: PALETTE.light.card })
  })
})

describe('reading counts per fermenter', () => {
  const names = { '1': 'iSpindel 1', '2': 'iSpindel 2' }

  it('names a source by its device, or Manual', () => {
    expect(sourceNameOf('manual', names)).toBe('Manual')
    expect(sourceNameOf('device-2', names)).toBe('iSpindel 2')
    expect(sourceNameOf('device-9', names)).toBe('Device 9')
  })

  it('counts and dates each fermenter, devices by id first, Manual last', () => {
    const rows = readingSummaryRows(
      [
        { device_id: null, timestamp: '2026-12-02T00:00:00Z' },
        { device_id: 2, timestamp: '2026-12-01T00:00:00Z' },
        { device_id: 10, timestamp: '2026-12-01T00:00:00Z' },
        { device_id: 2, timestamp: '2026-12-03T00:00:00Z' },
        { device_id: 2, timestamp: '2026-12-02T00:00:00Z' },
      ],
      names
    )
    expect(rows.map((r) => [r.key, r.name, r.count, r.last])).toEqual([
      ['device-2', 'iSpindel 2', 3, '2026-12-03T00:00:00Z'],
      ['device-10', 'Device 10', 1, '2026-12-01T00:00:00Z'],
      ['manual', 'Manual', 1, '2026-12-02T00:00:00Z'],
    ])
  })

  it('prints a missing figure as a dash', () => {
    expect(fixedOrDash(null, 2)).toBe('—')
    expect(fixedOrDash(undefined, 2)).toBe('—')
    expect(fixedOrDash(1.0123, 3)).toBe('1.012')
  })
})

describe('the reading form', () => {
  it('starts empty, at the local time now', () => {
    const form = emptyReadingForm()
    expect(form).toMatchObject({ gravity: '', pressure_bar: '', device_id: '', excluded: false })
    expect(form.timestamp).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
  })

  it('fills in from a reading to edit it', () => {
    expect(
      readingFormFrom({
        timestamp: '2026-12-06T09:00:12Z',
        gravity: 1.05,
        temperature: 19,
        ph: null,
        pressure_bar: 0,
        notes: null,
        device_id: 2,
        excluded: true,
      })
    ).toEqual({
      timestamp: toLocalInput('2026-12-06T09:00:12Z'),
      gravity: '1.05',
      temperature: '19',
      ph: '',
      pressure_bar: '0',
      notes: '',
      device_id: '2',
      excluded: true,
    })
  })

  it('sends a new reading with its fermenter and without `excluded`', () => {
    const body = readingPayload(
      { ...emptyReadingForm(), timestamp: '2026-12-06T10:30', gravity: '1.012', pressure_bar: '0', device_id: '2' },
      null
    )
    expect(body).toEqual({
      timestamp: new Date('2026-12-06T10:30').toISOString(),
      gravity: 1.012,
      temperature: null,
      ph: null,
      pressure_bar: 0,
      notes: null,
      device_id: 2,
    })
  })

  it("keeps an edited reading's own instant when the time box was not touched", () => {
    const reading = { id: 5, timestamp: '2026-12-06T09:00:12.345Z', device_id: 2 }
    const form = { ...readingFormFrom(reading), notes: 'checked', excluded: true }
    const body = readingPayload(form, reading)
    expect(body.timestamp).toBe('2026-12-06T09:00:12.345Z')
    expect(body.excluded).toBe(true)
    // An edit keeps the fermenter it was filed under: no device_id is sent.
    expect('device_id' in body).toBe(false)
    // A changed time box is sent as typed.
    const moved = readingPayload({ ...form, timestamp: '2026-12-06T11:00' }, reading)
    expect(moved.timestamp).toBe(new Date('2026-12-06T11:00').toISOString())
  })
})
