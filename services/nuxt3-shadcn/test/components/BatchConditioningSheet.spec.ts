/**
 * The conditioning edit sheet (T7c).
 *
 * Like the packaging sheet's spec, these go through the real request path
 * rather than mocking the component's own layer: the real `createAuthFetch`
 * from `lib/authFetch.ts` sits in front of a stubbed network boundary, and the
 * real `useApi`/`useBatches` run on top of it. So what is asserted is the body
 * that actually goes to `PUT /batches/{id}` and the sentence that actually
 * reaches the brewer.
 *
 * Four things here are worth a test because each one is a bug that has already
 * happened somewhere in this app or would be one:
 *
 *  1. **Pre-fill**, including seeding the planned packaging date from an
 *     existing `keg_day` task -- without it, saving the temperature on live's
 *     batch 3 would clear that task's date, because the column is
 *     authoritative and the server upserts the task to match.
 *  2. **An empty box is null**, not 0 and not today.
 *  3. **A refusal keeps the sheet open** with the input kept and the server's
 *     own sentence on screen (the review rule).
 *  4. **A non-numeric temperature is sent as typed**, so the server can refuse
 *     it, rather than being quietly converted to null -- which would look like
 *     a save that cleared the field.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createAuthFetch } from '@/lib/authFetch'
import BatchConditioningSheet from '@/components/batch/BatchConditioningSheet.vue'
import type { BatchTask } from '@/composables/useBatches'
import { specGlobals } from '../utils/specGlobals'


interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

/** A batch in conditioning with nothing recorded about it. */
const BLANK_BATCH = { id: 11, status: 'conditioning' }

const FILLED_BATCH = {
  id: 11,
  status: 'conditioning',
  conditioning_start_date: '2026-10-10',
  conditioning_temp_c: 2.5,
  planned_packaging_date: '2026-10-24',
  conditioning_notes: 'Gelatine on the 12th.',
}

const kegDayTask = (scheduled: string | null): BatchTask =>
  ({
    id: 7,
    batch_id: 11,
    parent_id: null,
    title: 'Kegging Day',
    is_milestone: true,
    milestone_type: 'keg_day',
    scheduled_date: scheduled,
    duration_days: 1,
    completed_at: null,
    notes: null,
    sort_order: 8,
  }) as BatchTask

function installFetch(
  handler: (recorded: Recorded) => { status: number; body?: unknown }
) {
  const recorded: Recorded[] = []

  const baseFetch = vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const entry: Recorded = {
      url: typeof input === 'string' ? input : String(input),
      method: (init.method || 'GET').toUpperCase(),
      body: init.body ? JSON.parse(init.body as string) : null,
    }
    recorded.push(entry)
    const r = handler(entry)
    return {
      ok: r.status >= 200 && r.status < 300,
      status: r.status,
      statusText: r.status >= 400 ? 'Error' : 'OK',
      json: async () => r.body ?? {},
    } as unknown as Response
  })

  vi.stubGlobal(
    'fetch',
    createAuthFetch({
      baseFetch: baseFetch as unknown as typeof fetch,
      apiBase: '/api',
      onUnauthorized: vi.fn(),
    })
  )

  return recorded
}

/** The default handler: the save succeeds. */
const defaultHandler = (r: Recorded) => {
  if (r.method === 'PUT' && r.url.includes('/batches/')) {
    return { status: 200, body: { ...BLANK_BATCH, ...(r.body ?? {}) } }
  }
  return { status: 200, body: {} }
}

const mountOptions = (batch: any, tasks: BatchTask[]) => ({
  props: { open: true, batch, tasks },
  global: {
    stubs: {
      // Radix portals its content to document.body, where `wrapper.find`
      // cannot see it. These keep the sheet's own markup inline and findable.
      AlertDialog: { template: '<div><slot /></div>' },
      AlertDialogContent: {
        template: '<div data-testid="conditioning-sheet"><slot /></div>',
      },
      AlertDialogHeader: { template: '<div><slot /></div>' },
      AlertDialogTitle: { template: '<h2><slot /></h2>' },
      AlertDialogDescription: { template: '<p><slot /></p>' },
      AlertDialogFooter: { template: '<div><slot /></div>' },
      Icon: true,
    },
  },
})

async function mountSheet(
  held: { current?: VueWrapper<any> },
  batch: any = BLANK_BATCH,
  tasks: BatchTask[] = []
) {
  const wrapper = mount(BatchConditioningSheet, mountOptions(batch, tasks))
  held.current = wrapper
  await flushPromises()
  return wrapper
}

const putCalls = (recorded: Recorded[]) =>
  recorded.filter((r) => r.method === 'PUT' && r.url.includes('/batches/'))

describe('BatchConditioningSheet (T7c)', () => {
  const held: { current?: VueWrapper<any> } = {}

  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '/api',
      normalizePath: (path: string) =>
        path.startsWith('/api') ? path.slice(4) : path,
      buildUrl: (path: string) => `/api${path}`,
      checkHealth: vi.fn().mockResolvedValue(true),
      logConfig: vi.fn(),
    }))
  })

  afterEach(() => {
    held.current?.unmount()
    held.current = undefined
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  // ── pre-fill ─────────────────────────────────────────────────────────────

  it('opens with the four inputs, each at phone size', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    for (const id of ['#cond-start', '#cond-temp', '#cond-planned']) {
      const input = wrapper.find(id)
      expect(input.exists()).toBe(true)
      // 44px targets, the T7b2 convention.
      expect(input.classes()).toContain('h-11')
    }
    expect(wrapper.find('#cond-notes').exists()).toBe(true)
    // A numeric keypad for the temperature, a native picker for the dates.
    expect(wrapper.find('#cond-temp').attributes('inputmode')).toBe('decimal')
    expect(wrapper.find('#cond-start').attributes('type')).toBe('date')
    expect(wrapper.find('#cond-planned').attributes('type')).toBe('date')
  })

  it('opens empty on a batch with nothing recorded', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    expect((wrapper.find('#cond-start').element as HTMLInputElement).value).toBe('')
    expect((wrapper.find('#cond-temp').element as HTMLInputElement).value).toBe('')
    expect((wrapper.find('#cond-planned').element as HTMLInputElement).value).toBe('')
    expect(
      (wrapper.find('#cond-notes').element as HTMLTextAreaElement).value
    ).toBe('')
  })

  it('pre-fills from what is already recorded', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, FILLED_BATCH)

    expect((wrapper.find('#cond-start').element as HTMLInputElement).value).toBe(
      '2026-10-10'
    )
    expect((wrapper.find('#cond-temp').element as HTMLInputElement).value).toBe(
      '2.5'
    )
    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-10-24')
    expect(
      (wrapper.find('#cond-notes').element as HTMLTextAreaElement).value
    ).toBe('Gelatine on the 12th.')
  })

  it('seeds the planned date from an existing keg_day task', async () => {
    // Live's batches 3 and 34 each carry one of these and have no
    // `planned_packaging_date`. The column is authoritative and saving upserts
    // the task to match it, so a blank box here would clear the task's date
    // the first time anything else on this form was saved.
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BLANK_BATCH, [
      kegDayTask('2026-06-22'),
    ])

    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-06-22')
  })

  it('prefers the column over the task when both exist', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, FILLED_BATCH, [
      kegDayTask('2026-06-22'),
    ])

    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-10-24')
  })

  it('ignores a keg_day task with no date', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BLANK_BATCH, [kegDayTask(null)])

    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('')
  })

  it('seeds when the tasks arrive after the sheet is open', async () => {
    // The seeding must not depend on winning a race (a non-blocking
    // review point). If the sheet opened in the gap before the page's tasks
    // landed, the box would be blank and saving would clear a `keg_day` date
    // the brewer set months ago -- the exact loss the seeding prevents.
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BLANK_BATCH, [])
    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('')

    await wrapper.setProps({ tasks: [kegDayTask('2026-06-22')] })
    await flushPromises()

    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-06-22')
  })

  it('does not re-seed over a date the brewer has typed', async () => {
    // Including one he deliberately cleared: that is a decision to drop the
    // plan, not an empty box waiting to be filled in.
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, BLANK_BATCH, [])

    await wrapper.find('#cond-planned').setValue('2026-11-02')
    await wrapper.setProps({ tasks: [kegDayTask('2026-06-22')] })
    await flushPromises()
    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-11-02')

    await wrapper.find('#cond-planned').setValue('')
    await wrapper.setProps({ tasks: [kegDayTask('2026-06-30')] })
    await flushPromises()
    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('')
  })

  it('does not re-seed when the column already has a date', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, FILLED_BATCH, [])

    await wrapper.setProps({ tasks: [kegDayTask('2026-06-22')] })
    await flushPromises()

    expect(
      (wrapper.find('#cond-planned').element as HTMLInputElement).value
    ).toBe('2026-10-24')
  })

  // ── saving ───────────────────────────────────────────────────────────────

  it('sends what was typed, and null for what was not', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#cond-start').setValue('2026-10-10')
    await wrapper.find('#cond-temp').setValue('2.5')
    await wrapper.find('#cond-notes').setValue('  Gelatine on the 12th.  ')
    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    expect(putCalls(recorded)).toHaveLength(1)
    expect(putCalls(recorded)[0].body).toEqual({
      conditioning_start_date: '2026-10-10',
      conditioning_temp_c: 2.5,
      // Empty is null -- never 0, and never today's date.
      planned_packaging_date: null,
      conditioning_notes: 'Gelatine on the 12th.',
    })
    // No status, by any route: since #399 this path cannot set one.
    expect(putCalls(recorded)[0].body).not.toHaveProperty('status')
  })

  it('clears a field that was emptied', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, FILLED_BATCH)

    await wrapper.find('#cond-temp').setValue('')
    await wrapper.find('#cond-notes').setValue('')
    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    expect(putCalls(recorded)[0].body).toMatchObject({
      conditioning_temp_c: null,
      conditioning_notes: null,
      // Untouched fields still go, because this is a field PUT and the form
      // holds the whole record.
      conditioning_start_date: '2026-10-10',
      planned_packaging_date: '2026-10-24',
    })
  })

  it('closes and reports the save', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('writes nothing on cancel', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, FILLED_BATCH)

    await wrapper.find('#cond-temp').setValue('18')
    await wrapper.find('[data-testid="conditioning-cancel"]').trigger('click')
    await flushPromises()

    expect(putCalls(recorded)).toHaveLength(0)
    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
    expect(wrapper.emitted('saved')).toBeUndefined()
  })

  // ── a refusal ────────────────────────────────────────────────────────────

  it('sends a non-numeric temperature as typed rather than as null', async () => {
    // Converting it here would look like a save that quietly cleared the
    // field. One definition of a valid temperature, and it is the schema's.
    const recorded = installFetch((r) => {
      if (r.method === 'PUT') {
        return {
          status: 422,
          body: {
            detail: [
              {
                loc: ['body', 'conditioning_temp_c'],
                msg: 'Input should be a valid number, unable to parse string as a number',
              },
            ],
          },
        }
      }
      return { status: 200, body: {} }
    })
    const wrapper = await mountSheet(held)

    // A number input refuses letters in a browser, but a paste, an autofill or
    // a stale form can still carry one; the component must not be the thing
    // that decides.
    // `<script setup>` bindings are reachable through `vm` at runtime but are
    // not in the component's public type.
    ;(wrapper.vm as any).raw.conditioning_temp_c = 'cold'
    await wrapper.vm.$nextTick()
    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    expect(putCalls(recorded)[0].body?.conditioning_temp_c).toBe('cold')
  })

  it('keeps the sheet open and shows the server sentence on a refusal', async () => {
    const recorded = installFetch((r) => {
      if (r.method === 'PUT') {
        return {
          status: 422,
          body: {
            detail: [
              {
                loc: ['body', 'conditioning_temp_c'],
                msg: 'Input should be a valid number, unable to parse string as a number',
              },
            ],
          },
        }
      }
      return { status: 200, body: {} }
    })
    const wrapper = await mountSheet(held)

    await wrapper.find('#cond-start').setValue('2026-10-10')
    // `<script setup>` bindings are reachable through `vm` at runtime but are
    // not in the component's public type.
    ;(wrapper.vm as any).raw.conditioning_temp_c = 'cold'
    await wrapper.vm.$nextTick()
    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    expect(putCalls(recorded)).toHaveLength(1)
    // Still open, with everything still typed in.
    expect(wrapper.emitted('update:open')).toBeUndefined()
    expect(wrapper.emitted('saved')).toBeUndefined()
    expect((wrapper.find('#cond-start').element as HTMLInputElement).value).toBe(
      '2026-10-10'
    )
    // The server's own sentence, with the field named and not
    // "[object Object]".
    const error = wrapper.find('[data-testid="conditioning-error"]')
    expect(error.exists()).toBe(true)
    expect(error.text()).toBe(
      'Conditioning temp (C): Input should be a valid number, unable to parse string as a number'
    )
  })

  it('shows the refusal inside the action bar, with Save', async () => {
    // The review correction to T7b2: below the form, the sentence was off the
    // bottom of the dialog after the save that caused it.
    installFetch((r) =>
      r.method === 'PUT'
        ? { status: 400, body: { detail: 'Batch not found' } }
        : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    await wrapper.find('[data-testid="conditioning-save"]').trigger('click')
    await flushPromises()

    const bar = wrapper.find('[data-testid="conditioning-actions"]')
    expect(bar.classes()).toContain('sticky')
    expect(bar.find('[data-testid="conditioning-error"]').exists()).toBe(true)
    expect(bar.find('[data-testid="conditioning-save"]').exists()).toBe(true)
    expect(bar.text()).toContain('Batch not found')
  })
})
