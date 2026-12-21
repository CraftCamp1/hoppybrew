import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { flushPromises, mount } from '@vue/test-utils'
import BatchFermentationPhase from '@/components/batch/BatchFermentationPhase.vue'
import { batch34Plan } from './fermentationPlanFixture'
import { specGlobals } from '../utils/specGlobals'

// The phase fetches the batch's fermentation plan (7 Dec 2026). Answer it, so
// no spec here reaches for a real server.
let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => {
  fetchMock = vi.fn(() =>
    Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(batch34Plan()) })
  )
  specGlobals.fetch = fetchMock
})
afterEach(() => {
  vi.restoreAllMocks()
})

/**
 * Moving the batch on from fermentation. Kegging or bottling is the step into
 * conditioning (2.3.0): "Keg or bottle it" opens the packaging sheet, and
 * "Move to conditioning" is the plain move, with the record to follow.
 *
 * The old "Package Beer" button was switched off the unvalidated write path
 * (#399).
 *
 * It used to emit `update-batch` with `{ status: 'packaging' }`, which went to
 * `PUT /batches/{id}` -- no state-machine check, no history row -- and made a
 * `fermenting -> packaging` jump the transitions map does not allow, skipping
 * conditioning. `PUT /batches/{id}` now refuses `status` with a 422, so had
 * this stayed as it was, the button would simply have broken.
 *
 * What the test fixes in place is the thing that could regress quietly: that
 * **no** payload containing `status` leaves this component.
 */

const mountPhase = (status = 'fermenting') =>
  mount(BatchFermentationPhase, {
    props: {
      batch: asBatch({ id: 7, status, fermentation_started_at: '2026-12-07T17:45:00Z' }),
    },
    global: {
      stubs: {
        FermentationTracker: true,
        Icon: true,
        // Its own spec; here only whether it was opened.
        BatchPackagingSheet: {
          props: ['open', 'batch', 'recordOnly'],
          template:
            '<div data-testid="sheet" :data-open="String(open)" :data-record-only="String(recordOnly)" />',
        },
      },
    },
  })

const buttonLabelled = (wrapper: ReturnType<typeof mountPhase>, text: string) =>
  wrapper
    .findAll('button')
    .find((button) => button.text().includes(text))

describe('BatchFermentationPhase', () => {
  it('never emits a status through update-batch', () => {
    const wrapper = mountPhase()

    wrapper.findAll('button').forEach((button) => button.trigger('click'))

    const payloads = (wrapper.emitted('update-batch') ?? []).flat()
    expect(
      payloads.some(
        (payload) =>
          typeof payload === 'object' && payload !== null && 'status' in payload
      )
    ).toBe(false)
  })

  it('"Keg or bottle it" opens the packaging sheet, which moves the batch (2.3.0)', async () => {
    const wrapper = mountPhase()
    const sheet = () => wrapper.find('[data-testid="sheet"]')
    expect(sheet().attributes('data-open')).toBe('false')

    const button = buttonLabelled(wrapper, 'Keg or bottle it')
    expect(button).toBeDefined()
    await button!.trigger('click')

    expect(sheet().attributes('data-open')).toBe('true')
    // Not record-only: from fermenting the save is the move into conditioning.
    expect(sheet().attributes('data-record-only')).not.toBe('true')
    expect(wrapper.emitted('start-conditioning')).toBeUndefined()
    expect(wrapper.emitted('update-batch')).toBeUndefined()

    await (wrapper.findComponent('[data-testid="sheet"]') as any).vm.$emit('packaged')
    expect(wrapper.emitted('packaged')).toHaveLength(1)
  })

  it('waits for a fermenting batch before it offers the sheet', () => {
    const button = buttonLabelled(mountPhase('archived'), 'Keg or bottle it')
    expect(button!.attributes('disabled')).toBeDefined()
  })

  it('still offers the plain move into conditioning, to record later', async () => {
    const wrapper = mountPhase()

    const button = buttonLabelled(wrapper, 'Move to conditioning')
    expect(button).toBeDefined()
    await button!.trigger('click')

    expect(wrapper.emitted('start-conditioning')).toHaveLength(1)
  })

  it('hands the plan and the pitch time to the tracker, which is the page', async () => {
    const wrapper = mountPhase()
    await flushPromises()

    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/batches/7/fermentation/plan'
    )
    // Trend first: no plan cards above the chart; they are the tracker's Plan view.
    expect(wrapper.find('[data-testid="fermentation-now"]').exists()).toBe(false)
    const tracker = wrapper.findComponent({ name: 'FermentationTracker' })
    expect(tracker.props('plan')?.profile?.id).toBe(103)
    expect(tracker.props('startedAt')).toBe('2026-12-07T17:45:00Z')
    expect(tracker.props('savingPitch')).toBe(false)
  })

  it('sends a corrected pitch time up as a batch update, never a status', async () => {
    const wrapper = mountPhase()
    await flushPromises()

    const tracker = wrapper.findComponent({ name: 'FermentationTracker' })
    tracker.vm.$emit('update-pitch-time', '2026-12-08T06:10:00.000Z')
    await flushPromises()

    const [payload] = wrapper.emitted('update-batch')![0] as [Record<string, unknown>]
    expect(payload).toEqual({ fermentation_started_at: '2026-12-08T06:10:00.000Z' })
    expect(tracker.props('savingPitch')).toBe(true)
  })

  it('without a plan from the server, still shows the readings', async () => {
    fetchMock.mockImplementation(() =>
      Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({}) })
    )
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const wrapper = mountPhase()
    await flushPromises()
    const tracker = wrapper.findComponent({ name: 'FermentationTracker' })
    expect(tracker.exists()).toBe(true)
    expect(tracker.props('plan')).toBeNull()
  })

  it('says what comes next', () => {
    const text = mountPhase().text()
    expect(text).toContain('Keg or bottle it')
    expect(text).toContain('conditioning, in the keg or the bottle')
  })
})
