/**
 * Timeline notes in the fermentation tracker, split out of
 * FermentationTracker.vue (#66): the "Add note here" box, which fermenters a
 * note can name, and what a saved note reloads.
 */
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { computed, defineComponent, h, ref } from 'vue'

import { chartClickBox, useFermentationNotes } from '@/composables/useFermentationNotes'
import { groupBySource } from '@/composables/useFermentationSeries'
import { specGlobals } from '../utils/specGlobals'

const CHART_DATA = {
  timestamps: ['2026-12-06T09:00:00Z', '2026-12-06T09:05:00Z'],
  gravity: [1.06, 1.061],
  temperature: [19, 19.4],
  ph: [null, null] as (number | null)[],
  abv: [0, 0],
  attenuation: [0, 0],
  device_id: [3, 1],
  reading_id: [1, 2],
  devices: { '1': 'iSpindel 1', '3': 'iSpindel 3' },
}

const NOTE = {
  id: 7,
  batch_id: 34,
  starts_at: '2026-12-06T10:00:00Z',
  ends_at: null as string | null,
  device_id: null as number | null,
  kind: 'observation',
  title: 'Krausen',
  body: null as string | null,
  source: 'user',
  created_at: '2026-12-06T10:00:00Z',
  updated_at: '2026-12-06T10:00:00Z',
}

const respond = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })

const setup = (fetchImpl: (url: string, init?: RequestInit) => unknown = () => respond([NOTE])) => {
  specGlobals.fetch = vi.fn(fetchImpl)
  const renderCharts = vi.fn()
  const refreshData = vi.fn(() => Promise.resolve())
  const chartData = ref<any>(CHART_DATA)
  const chartEl = ref<HTMLElement | null>(document.createElement('div'))
  Object.defineProperty(chartEl.value, 'clientWidth', { value: 500 })
  let api!: ReturnType<typeof useFermentationNotes>
  mount(
    defineComponent({
      setup() {
        api = useFermentationNotes({
          batchId: () => 34,
          feedingDevices: ref([{ id: 2, name: 'iSpindel 2' }, { id: 1, name: 'Old name' }]),
          chartSources: computed(() => groupBySource(chartData.value)),
          chartEl,
          hasChartData: () => !!chartData.value,
          renderCharts,
          refreshData,
        })
        return () => h('div')
      },
    })
  )
  return { api, renderCharts, refreshData, fetch: specGlobals.fetch as ReturnType<typeof vi.fn> }
}

describe('chartClickBox', () => {
  const click = { time: 0, deviceId: null as number | null, chartX: 450, chartY: 30 }

  it('keeps the box inside the chart and above the pointer', () => {
    expect(chartClickBox(click, 500)).toMatchObject({ left: 220, top: 0 })
    expect(chartClickBox({ ...click, chartX: 100, chartY: 200 }, 1000)).toMatchObject({ left: 100, top: 152 })
    // A chart narrower than the box: pinned to the left edge.
    expect(chartClickBox(click, 200)).toMatchObject({ left: 0 })
  })
})

describe('useFermentationNotes', () => {
  afterEach(() => vi.restoreAllMocks())

  it('offers the feeding devices and the chart\'s fermenters, by id, the chart naming them', () => {
    const { api } = setup()
    expect(api.noteDevices.value).toEqual([
      { id: 1, name: 'iSpindel 1' },
      { id: 2, name: 'iSpindel 2' },
      { id: 3, name: 'iSpindel 3' },
    ])
  })

  it('places "Add note here" where the chart was clicked and names the fermenter', () => {
    const { api } = setup()
    api.onChartClick({ time: Date.parse('2026-12-06T10:00:00Z'), deviceId: 3, chartX: 400, chartY: 100 })
    expect(api.chartClick.value).toMatchObject({ left: 220, top: 52, deviceId: 3 })
    expect(api.chartClickLabel.value).toMatch(/ · iSpindel 3$/)
    // Opening the dialog from it closes the box and carries the time and fermenter.
    api.addNoteFromChart()
    expect(api.chartClick.value).toBeNull()
    expect(api.noteDialog.value).toMatchObject({
      open: true,
      mode: 'note',
      draft: { startsAt: Date.parse('2026-12-06T10:00:00Z'), deviceId: 3 },
    })
  })

  it('loads the notes and redraws the chart, unless told not to', async () => {
    const { api, renderCharts } = setup()
    await api.fetchAnnotations({ render: false })
    expect(api.annotations.value).toHaveLength(1)
    expect(renderCharts).not.toHaveBeenCalled()
    await api.fetchAnnotations()
    expect(renderCharts).toHaveBeenCalledTimes(1)
  })

  it('keeps the readings when the notes cannot be loaded', async () => {
    const { api } = setup(() => respond({ detail: 'down' }, 500))
    vi.spyOn(console, 'error').mockImplementation(() => {})
    await api.fetchAnnotations()
    expect(api.annotations.value).toEqual([])
  })

  it('opens a note by id from the chart', async () => {
    const { api } = setup()
    await api.fetchAnnotations({ render: false })
    api.openNoteById(99)
    expect(api.noteDialog.value.open).toBe(false)
    api.openNoteById(7)
    expect(api.noteDialog.value).toMatchObject({ open: true, note: { id: 7 } })
  })

  it('saves a new note and reloads the notes', async () => {
    const { api, fetch, refreshData } = setup((url, init) =>
      init?.method === 'POST' ? respond({ ...NOTE, id: 8 }, 201) : respond([NOTE])
    )
    api.openNoteDialog({ draft: { startsAt: 0 } })
    await api.saveNote({ title: 'New', kind: 'observation', starts_at: 'x' } as any)
    expect(fetch.mock.calls.map(([url, init]: any[]) => `${init?.method ?? 'GET'} ${url}`)).toEqual([
      'POST http://localhost:8000/batches/34/annotations',
      'GET http://localhost:8000/batches/34/annotations',
    ])
    expect(api.noteDialog.value).toMatchObject({ open: false, busy: false, error: null })
    expect(refreshData).not.toHaveBeenCalled()
  })

  it('hides readings with a note in one request and reloads everything', async () => {
    const { api, fetch, refreshData } = setup(() => respond({ count: 2 }))
    api.openNoteDialog({ mode: 'hide', draft: { startsAt: 0 }, selection: { reading_ids: [1, 2] } })
    await api.saveNote({ title: 'Handled', kind: 'action' } as any)
    const [url, init] = fetch.mock.calls[0] as any[]
    expect(url).toBe('http://localhost:8000/batches/34/fermentation/readings/exclude')
    expect(JSON.parse(init.body)).toEqual({
      reading_ids: [1, 2],
      excluded: true,
      note_title: 'Handled',
      note_body: null,
      note_kind: 'action',
    })
    expect(refreshData).toHaveBeenCalledTimes(1)
    expect(api.noteDialog.value.open).toBe(false)
  })

  it('shows why a note was not saved and keeps the dialog open', async () => {
    const { api } = setup(() => respond({ detail: 'Title too long' }, 422))
    api.openNoteDialog({ draft: { startsAt: 0 } })
    await api.saveNote({ title: 'x', kind: 'observation' } as any)
    expect(api.noteDialog.value.open).toBe(true)
    expect(api.noteDialog.value.error).toBeTruthy()
    expect(api.noteDialog.value.busy).toBe(false)
  })
})
