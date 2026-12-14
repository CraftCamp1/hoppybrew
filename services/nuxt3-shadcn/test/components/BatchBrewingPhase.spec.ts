/**
 * The brewing phase's Brew Log (#548).
 *
 * It used to show three made-up rows ("Mash started at 65°C", "pH reading:
 * 5.36", "Temperature holding steady") on every batch, kept typed notes in
 * memory only, and opened `MeasurementDialog` / `LogEntryDialog`, which do not
 * exist. Now it is the batch's timeline notes (`/batches/{id}/annotations`),
 * and adding to it writes one.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import { NOTE_TITLE_MAX, quickNotePayload } from '@/composables/useBrewLog'
import { specGlobals } from '../utils/specGlobals'

vi.mock('@/components/ui/dialog', () => {
  const pass = { template: '<div><slot /></div>' }
  return {
    Dialog: { props: ['open'], template: '<div v-if="open" data-testid="dialog"><slot /></div>' },
    DialogContent: pass,
    DialogDescription: pass,
    DialogFooter: pass,
    DialogHeader: pass,
    DialogTitle: pass,
  }
})

const NOTE = {
  id: 5,
  batch_id: 12,
  starts_at: '2026-12-10T08:30:00Z',
  ends_at: null as string | null,
  device_id: null as number | null,
  device_name: null as string | null,
  kind: 'auto',
  title: 'Status: brewing',
  body: null as string | null,
  source: 'system',
  system_key: 'status:9',
}

const respond = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })

let notes: any[]
let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => {
  notes = [NOTE]
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') {
      const body = JSON.parse(String(init.body))
      const created = { ...body, id: 6, batch_id: 12, source: 'user', system_key: null }
      notes = [...notes, created]
      return respond(created, 201)
    }
    return respond(notes)
  })
  specGlobals.fetch = fetchMock
})
afterEach(() => {
  vi.restoreAllMocks()
})

const mountPhase = () =>
  mount(BatchBrewingPhase, {
    props: { batch: { id: 12, batch_name: 'Batch 12', status: 'brewing' } },
    global: { stubs: { BatchBrewDayWorkflow: true, Icon: true } },
  })

const posts = () => fetchMock.mock.calls.filter(([, init]) => (init as RequestInit | undefined)?.method === 'POST')

describe('BatchBrewingPhase Brew Log', () => {
  it("shows the batch's notes from the API, and none of the old made-up rows", async () => {
    const wrapper = mountPhase()
    await flushPromises()

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/batches\/12\/annotations$/)
    const log = wrapper.get('[data-testid="brew-log"]')
    expect(log.findAll('[data-testid="note-row-title"]').map((t) => t.text())).toEqual(['Status: brewing'])
    expect(log.text()).not.toContain('Mash started')
    expect(log.text()).not.toContain('pH reading')
    expect(log.text()).not.toContain('Temperature holding steady')
    // The two dialogs that never resolved are gone.
    expect(wrapper.html()).not.toMatch(/measurementdialog|logentrydialog/i)
  })

  it('says so when the batch has no notes', async () => {
    notes = []
    const wrapper = mountPhase()
    await flushPromises()
    expect(wrapper.get('[data-testid="notes-empty"]').text()).toContain('No notes yet. Add one')
  })

  it('"Add note" opens the note dialog, which saves through the API', async () => {
    const wrapper = mountPhase()
    await flushPromises()
    expect(wrapper.find('[data-testid="note-form"]').exists()).toBe(false)

    await wrapper.get('[data-testid="notes-add"]').trigger('click')
    expect(wrapper.find('[data-testid="note-form"]').exists()).toBe(true)

    await wrapper.get('[data-testid="note-title"]').setValue('Mash in at 66 °C')
    await wrapper.get('[data-testid="note-form"]').trigger('submit')
    await flushPromises()

    expect(posts()).toHaveLength(1)
    const [url, init] = posts()[0]
    expect(url).toMatch(/\/batches\/12\/annotations$/)
    expect(JSON.parse(String((init as RequestInit).body))).toMatchObject({ title: 'Mash in at 66 °C', device_id: null })
    expect(wrapper.find('[data-testid="note-form"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid="note-row-title"]').map((t) => t.text())).toEqual([
      'Status: brewing',
      'Mash in at 66 °C',
    ])
  })

  it('saves a quick note as a note and clears the box', async () => {
    const wrapper = mountPhase()
    await flushPromises()

    await wrapper.get('[data-testid="brew-log-quick-note"]').setValue('pH 5.3 at 10 min\nadded 2 ml lactic')
    await wrapper.get('[data-testid="brew-log-quick-note-save"]').trigger('click')
    await flushPromises()

    expect(posts()).toHaveLength(1)
    expect(JSON.parse(String((posts()[0][1] as RequestInit).body))).toMatchObject({
      title: 'pH 5.3 at 10 min',
      body: 'pH 5.3 at 10 min\nadded 2 ml lactic',
      kind: 'observation',
    })
    expect((wrapper.get('[data-testid="brew-log-quick-note"]').element as HTMLTextAreaElement).value).toBe('')
    expect(wrapper.findAll('[data-testid="note-row-title"]').map((t) => t.text())).toContain('pH 5.3 at 10 min')
  })

  it('keeps a quick note that was not saved, and says why', async () => {
    const wrapper = mountPhase()
    await flushPromises()
    fetchMock.mockImplementation((_url: string, init?: RequestInit) =>
      init?.method === 'POST' ? respond({ detail: 'Batch not found' }, 404) : respond(notes)
    )

    await wrapper.get('[data-testid="brew-log-quick-note"]').setValue('Sparge done')
    await wrapper.get('[data-testid="brew-log-quick-note-save"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="brew-log-quick-note-error"]').text()).toBe('Batch not found')
    expect((wrapper.get('[data-testid="brew-log-quick-note"]').element as HTMLTextAreaElement).value).toBe('Sparge done')
  })

  it('shows why the notes could not be loaded', async () => {
    fetchMock.mockImplementation(() => respond({ detail: 'nope' }, 500))
    const wrapper = mountPhase()
    await flushPromises()
    expect(wrapper.get('[data-testid="brew-log-error"]').text()).toBe('Failed to fetch notes')
  })

  it('fetches the notes again when the page saved one from the header menu (#550)', async () => {
    const wrapper = mountPhase()
    await flushPromises()
    const gets = () => fetchMock.mock.calls.filter(([, init]) => !(init as RequestInit | undefined)?.method)
    expect(gets()).toHaveLength(1)

    notes = [...notes, { ...NOTE, id: 7, source: 'user', system_key: null, title: 'From the header' }]
    await wrapper.setProps({ notesRevision: 1 })
    await flushPromises()

    expect(gets()).toHaveLength(2)
    expect(wrapper.findAll('[data-testid="note-row-title"]').map((t) => t.text())).toContain('From the header')
  })
})

describe('BatchBrewingPhase header date (#550)', () => {
  const title = (batch: Record<string, unknown>) => {
    const wrapper = mount(BatchBrewingPhase, {
      props: { batch: { id: 12, batch_name: 'Batch 12', status: 'brewing', ...batch } },
      global: { stubs: { BatchBrewDayWorkflow: true, Icon: true } },
    })
    return wrapper.get('[data-testid="brew-day-title"]').text()
  }

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-11T10:00:00'))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it("shows the batch's brew date, not today's", () => {
    expect(title({ brew_date: '2026-12-06T00:00:00Z' })).toBe('Brew Day - 06/12/2026')
    expect(title({ brew_date: '2026-11-28' })).toBe('Brew Day - 28/11/2026')
  })

  it('shows no date rather than today when the batch has none', () => {
    expect(title({ brew_date: null })).toBe('Brew Day')
    expect(title({})).toBe('Brew Day')
  })
})

describe('quickNotePayload', () => {
  const now = Date.parse('2026-12-10T09:00:00Z')

  it('is nothing for blank text', () => {
    expect(quickNotePayload('  \n ', now)).toBeNull()
  })

  it('uses a one-line note as the title, with no body', () => {
    expect(quickNotePayload('  Sparge done  ', now)).toEqual({
      title: 'Sparge done',
      body: null,
      kind: 'observation',
      starts_at: '2026-12-10T09:00:00.000Z',
      ends_at: null,
      device_id: null,
    })
  })

  it('cuts a long first line to the title limit and keeps the whole text as the body', () => {
    const long = 'x'.repeat(200)
    const payload = quickNotePayload(long, now)!
    expect(payload.title!.length).toBe(NOTE_TITLE_MAX)
    expect(payload.title!.endsWith('…')).toBe(true)
    expect(payload.body).toBe(long)
  })
})
