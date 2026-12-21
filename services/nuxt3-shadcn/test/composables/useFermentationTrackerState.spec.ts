/**
 * The fermentation tracker's data and its reading form, split out of
 * FermentationTracker.vue (#66): what is loaded and derived, and when the
 * Add/Edit Reading form resets, asks for a fermenter and reloads.
 */
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

import type { EditableReading } from '@/composables/fermentationTracker'
import { useFermentationReadingForm } from '@/composables/useFermentationReadingForm'
import { useFermentationTrackerData } from '@/composables/useFermentationTrackerData'
import { specGlobals } from '../utils/specGlobals'

const CHART_DATA = {
  timestamps: ['2026-12-06T09:00:00Z', '2026-12-06T09:05:00Z', '2026-12-06T10:00:00Z'],
  gravity: [1.06, 1.061, null],
  temperature: [19, 19.4, 21],
  ph: [null, null, null] as (number | null)[],
  abv: [0, 0, null],
  attenuation: [0, 0, null],
  device_id: [1, 2, 2],
  reading_id: [11, 12, 13],
  flat_reading_id: [13],
  excluded_reading_id: [14, 15],
  devices: { '2': 'iSpindel 2 (chart)' },
}
const READINGS: EditableReading[] = [
  { id: 11, device_id: 1, timestamp: '2026-12-06T09:00:00Z' },
  { id: 12, device_id: 2, timestamp: '2026-12-06T09:05:00Z' },
  { id: 13, device_id: 2, timestamp: '2026-12-06T10:00:00Z' },
  { id: 16, device_id: null, timestamp: '2026-12-06T11:00:00Z', gravity: 1.05 },
]
const DEVICES = [
  { id: 1, name: 'iSpindel 1' },
  { id: 2, name: 'iSpindel 2' },
]

const respond = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)) })

const withSetup = <T>(fn: () => T): T => {
  let result!: T
  mount(defineComponent({ setup() { result = fn(); return () => h('div') } }))
  return result
}

describe('useFermentationTrackerData', () => {
  afterEach(() => vi.restoreAllMocks())

  it('loads the readings, chart data and devices and derives the lines from them', async () => {
    specGlobals.fetch = vi.fn((url: string) => {
      if (url.includes('/chart-data')) return respond(CHART_DATA)
      if (url.includes('/fermentation/readings')) return respond(READINGS)
      if (url.includes('/devices')) return respond(DEVICES)
      return respond([])
    })
    const data = withSetup(() => useFermentationTrackerData(() => 34, ref(false)))
    await Promise.all([data.fetchReadings(), data.fetchChartData(), data.fetchFeedingDevices()])
    expect(data.loading.value).toBe(false)
    expect(data.chartSources.value.map((s) => s.key)).toEqual(['device-1', 'device-2'])
    expect(data.multiSource.value).toBe(true)
    expect(Object.keys(data.colorBySource.value)).toEqual(['device-1', 'device-2'])
    // The chart's own names win over the device list's.
    expect(data.deviceNames.value).toEqual({ '1': 'iSpindel 1', '2': 'iSpindel 2 (chart)' })
    expect(data.readingCountOf('device-2')).toBe(2)
    expect(data.readingCountOf('manual')).toBe(1)
    expect(data.readingCountOf('device-9')).toBe(0)
    expect(data.flatReadingCount.value).toBe(1)
    expect(data.excludedReadingCount.value).toBe(2)
  })

  it('on the conditioning page asks for hand readings since its start and makes the chart from them', async () => {
    const urls: string[] = []
    specGlobals.fetch = vi.fn((url: string) => {
      urls.push(url)
      return respond([
        { id: 21, device_id: null, source: 'manual', timestamp: '2026-12-15T08:00:00Z', temperature: 3.1, pressure_bar: 0.75, gravity: 1.011 },
        { id: 22, device_id: null, source: 'manual', timestamp: '2026-12-16T08:00:00Z', temperature: 9, pressure_bar: 0.2, excluded: true },
      ])
    })
    const data = withSetup(() =>
      useFermentationTrackerData(() => 34, ref(false), {
        conditioning: () => ({ since: '2026-12-14T00:00:00.000Z', pressure: true }),
      })
    )
    await Promise.all([data.fetchReadings(), data.fetchChartData()])
    expect(urls).toHaveLength(1)
    expect(urls[0]).toContain('/batches/34/fermentation/readings?source=manual&since=2026-12-14T00%3A00%3A00.000Z')
    expect(data.chartSources.value.map((s) => s.key)).toEqual(['manual'])
    expect(data.chartData.value).toMatchObject({ temperature: [3.1], pressure_bar: [0.75], gravity: [null] })
    expect(data.excludedReadingCount.value).toBe(1)
    expect(data.multiSource.value).toBe(false)
  })

  it('reloads quietly when asked to, without the loading state', async () => {
    const seen: boolean[] = []
    const data = withSetup(() => useFermentationTrackerData(() => 34, ref(false)))
    specGlobals.fetch = vi.fn(() => {
      seen.push(data.loading.value)
      return respond([])
    })
    await data.fetchReadings({ quiet: true })
    await data.fetchReadings()
    expect(seen).toEqual([false, true])
    expect(data.loading.value).toBe(false)
  })

  it('shows an error for the readings, and carries on without devices', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    specGlobals.fetch = vi.fn(() => respond({ detail: 'down' }, 500))
    const data = withSetup(() => useFermentationTrackerData(() => 34, ref(false)))
    await data.fetchReadings()
    expect(data.error.value).toBe('Failed to fetch readings')
    await data.fetchFeedingDevices()
    expect(data.feedingDevices.value).toEqual([])
    await data.fetchChartData()
    expect(data.chartData.value).toBeNull()
  })
})

describe('useFermentationReadingForm', () => {
  afterEach(() => vi.restoreAllMocks())

  const setup = (devices = DEVICES) => {
    const refreshData = vi.fn(() => Promise.resolve())
    const form = withSetup(() =>
      useFermentationReadingForm({
        batchId: () => 34,
        readings: ref(READINGS),
        feedingDevices: ref(devices),
        refreshData,
      })
    )
    return { form, refreshData }
  }

  it('asks a new reading for its fermenter, never an edit', () => {
    const { form } = setup()
    expect(form.fermenterRequired.value).toBe(true)
    form.openReadingById(16)
    expect(form.fermenterRequired.value).toBe(false)
    expect(setup([]).form.fermenterRequired.value).toBe(false)
  })

  it('opens the reading behind a chart point, and resets when the dialog closes', async () => {
    const { form } = setup()
    form.openReadingById(999)
    expect(form.showReadingDialog.value).toBe(false)
    form.openReadingById(16)
    expect(form.showReadingDialog.value).toBe(true)
    expect(form.formData.value.gravity).toBe('1.05')
    await nextTick()
    // Opened for an edit: the time box keeps the reading's time.
    expect(form.editingReading.value?.id).toBe(16)
    form.showReadingDialog.value = false
    await nextTick()
    expect(form.editingReading.value).toBeNull()
    expect(form.formData.value.gravity).toBe('')
  })

  it('will not save a new reading without its fermenter', async () => {
    const alert = vi.fn()
    vi.stubGlobal('alert', alert)
    specGlobals.fetch = vi.fn()
    const { form, refreshData } = setup()
    await form.saveReading()
    expect(alert).toHaveBeenCalledWith('Choose the fermenter this reading was taken from.')
    expect(specGlobals.fetch).not.toHaveBeenCalled()
    expect(refreshData).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it("saves, closes and reloads; a refusal shows the backend's reason", async () => {
    const alert = vi.fn()
    vi.stubGlobal('alert', alert)
    specGlobals.fetch = vi.fn(() => respond({}))
    const { form, refreshData } = setup()
    form.showReadingDialog.value = true
    form.formData.value.device_id = '2'
    form.formData.value.gravity = '1.010'
    await form.saveReading()
    const [url, init] = specGlobals.fetch.mock.calls[0]
    expect(url).toBe('http://localhost:8000/batches/34/fermentation/readings')
    expect(JSON.parse(init.body)).toMatchObject({ gravity: 1.01, device_id: 2 })
    expect(form.showReadingDialog.value).toBe(false)
    expect(refreshData).toHaveBeenCalledTimes(1)

    specGlobals.fetch = vi.fn(() => respond({ detail: 'A reading already exists at that time' }, 409))
    form.formData.value.device_id = '2'
    await form.saveReading()
    expect(alert).toHaveBeenCalledWith('Error saving reading: A reading already exists at that time')
    vi.unstubAllGlobals()
  })
})
