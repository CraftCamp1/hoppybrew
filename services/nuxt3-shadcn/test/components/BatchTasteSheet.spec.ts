/**
 * The sheet for one tasting: a new one, or one to edit or delete.
 *
 * Like its conditioning and packaging siblings' specs, these go through the
 * real request path rather than mocking the component's own layer: the real
 * `createAuthFetch` from `lib/authFetch.ts` sits in front of a stubbed network
 * boundary, and the real `useBatchTastings` runs on top of it. So what is
 * asserted is the body that actually goes to `/batches/{id}/tastings` and the
 * sentence that actually reaches the brewer.
 *
 * Four things here are worth a test because each one is a bug that has already
 * happened somewhere in this app or would be one:
 *
 *  1. **Pre-fill** from the record it is about to overwrite.
 *  2. **An empty box is null**, not 0 -- which on a 0-100 rating scale is the
 *     whole reason the column has a CHECK excluding 0.
 *  3. **A refusal keeps the sheet open** with the input kept and the server's
 *     own sentence on screen (the review rule).
 *  4. **A rating that is not valid is sent as typed**, including a 0, so the
 *     server can refuse it, rather than being quietly converted to null or
 *     clamped -- either of which would look like a save that changed what the
 *     brewer wrote.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createAuthFetch } from '@/lib/authFetch'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import type { Tasting } from '@/lib/tastings'
import { specGlobals } from '../utils/specGlobals'


interface Recorded {
  url: string
  method: string
  body: Record<string, any> | null
}

/** From before tastings had a date: a note and a rating of 81. */
const UNDATED: Tasting = {
  id: 5,
  tasted_at: null,
  rating: 81,
  notes: 'There is a lack of CO2 which makes the beer feel flat.',
  flavours: [],
}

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
  return { status: r.method === 'DELETE' ? 204 : 200, body: r.method === 'GET' ? [] : {} }
}

/** What the server actually says about a rating of 0. */
const RATING_REFUSED = {
  status: 422,
  body: {
    detail: [
      {
        loc: ['body', 'rating'],
        msg: 'Input should be greater than or equal to 1',
        type: 'greater_than_equal',
      },
    ],
  },
}

const mountOptions = (tasting: Tasting | null) => ({
  props: { open: true, batchId: 11, tasting },
  global: {
    stubs: {
      // Radix portals its content to document.body, where `wrapper.find`
      // cannot see it. These keep the sheet's own markup inline and findable.
      AlertDialog: { template: '<div><slot /></div>' },
      AlertDialogContent: {
        template: '<div data-testid="taste-sheet"><slot /></div>',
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
  tasting: Tasting | null = null
) {
  const wrapper = mount(BatchTasteSheet, mountOptions(tasting))
  held.current = wrapper
  await flushPromises()
  return wrapper
}

const writes = (recorded: Recorded[]) => recorded.filter((r) => r.method !== 'GET')

describe('BatchTasteSheet (T7d)', () => {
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

  // ── pre-fill and phone sizing ────────────────────────────────────────────

  it('opens with both inputs, the rating at phone size', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    const rating = wrapper.find('#taste-rating')
    expect(rating.exists()).toBe(true)
    // 44px target, the T7b2 convention.
    expect(rating.classes()).toContain('h-11')
    // A numeric keypad: a rating is a whole number.
    expect(rating.attributes('inputmode')).toBe('numeric')
    expect(rating.attributes('step')).toBe('1')
    expect(wrapper.find('#taste-notes').exists()).toBe(true)
  })

  it('opens empty on a batch with nothing recorded', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    expect(
      (wrapper.find('#taste-notes').element as HTMLTextAreaElement).value
    ).toBe('')
    expect(
      (wrapper.find('#taste-rating').element as HTMLInputElement).value
    ).toBe('')
  })

  it('pre-fills from what is already recorded', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held, UNDATED)

    expect(
      (wrapper.find('#taste-notes').element as HTMLTextAreaElement).value
    ).toContain('lack of CO2')
    expect(
      (wrapper.find('#taste-rating').element as HTMLInputElement).value
    ).toBe('81')
  })

  it('says out loud that 0 is not a rating', async () => {
    // It looks like a legal answer on a 0-100 scale and it is the one value
    // this refuses, so saying it beats a 422 the brewer has to interpret.
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    expect(wrapper.text()).toContain('1 to 100')
    expect(wrapper.text()).toContain('Leave it empty')
  })

  // ── saving ───────────────────────────────────────────────────────────────

  it('sends the record and closes on success', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-notes').setValue('Grapefruit, dry finish.')
    await wrapper.find('#taste-rating').setValue('88')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    const calls = writes(recorded)
    expect(calls).toHaveLength(1)
    expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/batches/11/tastings' })
    expect(calls[0].body).toEqual({
      tasted_at: expect.any(String),
      notes: 'Grapefruit, dry finish.',
      rating: 88,
      flavours: [],
    })
    // Dated today, without anybody having to say so.
    expect(Math.abs(Date.now() - Date.parse(calls[0].body?.tasted_at))).toBeLessThan(60_000)
    expect(wrapper.emitted('saved')).toHaveLength(1)
    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
  })

  it('picks flavours in the same sheet and keeps what was typed', async () => {
    const recorded = installFetch(defaultHandler)
    // `from-the-future` is a key of a newer version: it is kept, not dropped.
    const wrapper = await mountSheet(held, {
      ...UNDATED,
      flavours: [{ key: 'orange', strength: 2 }, { key: 'from-the-future', strength: 1 }],
    })
    expect(wrapper.find('[data-testid="tasted-orange"]').text()).toContain('Orange')
    expect(wrapper.find('[data-testid="tasted-from-the-future"]').text()).toContain('From the future')

    await wrapper.find('#taste-notes').setValue('Something soapy.')
    await wrapper.find('[data-testid="pick-flavours"]').trigger('click')
    expect(wrapper.find('[data-testid="taste-save"]').exists()).toBe(false)
    await wrapper.find('[data-testid="flavour-search"]').setValue('washing-up liquid')
    await wrapper.find('[data-testid="flavour-row-soapy"]').trigger('click')
    expect(wrapper.find('[data-testid="flavour-row-soapy"]').attributes('aria-checked')).toBe('true')
    // One tap says how strong it was, right where it was picked.
    const strong = wrapper.findAll('[data-testid="flavour-picker"] [data-testid="flavour-strength-soapy"] button')[2]
    expect(strong.text()).toBe('Strong')
    await strong.trigger('click')
    expect(strong.attributes('aria-pressed')).toBe('true')
    await wrapper.find('[data-testid="flavours-done"]').trigger('click')

    await wrapper.find('[aria-label="Remove Orange"]').trigger('click')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body).toEqual({
      tasted_at: null,
      notes: 'Something soapy.',
      rating: 81,
      flavours: [{ key: 'from-the-future', strength: 1 }, { key: 'soapy', strength: 3 }],
    })
  })

  it('takes a strength back with a second tap', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, { ...UNDATED, flavours: [{ key: 'orange', strength: 2 }] })
    const [hint, clear] = wrapper.findAll('[data-testid="flavour-strength-orange"] button')
    await hint.trigger('click')
    expect(hint.attributes('aria-pressed')).toBe('true')
    expect(clear.attributes('aria-pressed')).toBe('false')
    await hint.trigger('click')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()
    expect(writes(recorded)[0].body?.flavours).toEqual([{ key: 'orange', strength: null }])
  })

  // ── the date ─────────────────────────────────────────────────────────────

  it('says when a date is not known, and takes one later', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, UNDATED)
    expect(wrapper.find('[data-testid="taste-date-unknown"]').exists()).toBe(true)
    await wrapper.find('#taste-date').setValue('2026-03-04')
    expect(wrapper.find('[data-testid="taste-date-unknown"]').exists()).toBe(false)
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()
    expect(writes(recorded)[0].body?.tasted_at).toBe('2026-03-04T00:00:00Z')
  })

  // ── deleting ─────────────────────────────────────────────────────────────

  it('asks before it deletes', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, UNDATED)
    await wrapper.find('[data-testid="taste-delete"]').trigger('click')
    expect(writes(recorded)).toHaveLength(0)
    await wrapper.find('[data-testid="taste-keep"]').trigger('click')
    expect(wrapper.find('[data-testid="taste-save"]').exists()).toBe(true)

    await wrapper.find('[data-testid="taste-delete"]').trigger('click')
    await wrapper.find('[data-testid="taste-delete-confirm"]').trigger('click')
    await flushPromises()
    expect(writes(recorded)).toMatchObject([{ method: 'DELETE', url: '/api/batches/11/tastings/5' }])
    expect(wrapper.emitted('saved')).toHaveLength(1)
    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
  })

  it('has nothing to delete on a new one', async () => {
    installFetch(defaultHandler)
    const wrapper = await mountSheet(held)
    expect(wrapper.find('[data-testid="taste-delete"]').exists()).toBe(false)
  })

  it('sends null, not 0 and not an empty string, for a cleared box', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, UNDATED)

    await wrapper.find('#taste-notes').setValue('')
    await wrapper.find('#taste-rating').setValue('')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0]).toMatchObject({
      method: 'PUT',
      url: '/api/batches/11/tastings/5',
      body: { tasted_at: null, notes: null, rating: null, flavours: [] },
    })
  })

  it('trims a note down to null rather than storing whitespace', async () => {
    // An empty tasting record reads like a judgement that says nothing, which
    // is worse than "not recorded" because it looks deliberate.
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-notes').setValue('   \n  ')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body?.notes).toBeNull()
  })

  it('sends a 0 as a 0 so the server refuses it', async () => {
    // The sheet does not decide that a 0 means "unrated" -- that is a guess
    // about what the brewer meant, and the one definition of a valid rating
    // lives in the schema and the CHECK, not in a third copy here.
    const recorded = installFetch((r) =>
      r.method === 'POST' ? RATING_REFUSED : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-rating').setValue('0')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body?.rating).toBe(0)
  })

  it('sends scientific notation as the number it is, for the server to refuse', async () => {
    // A number input accepts `1e5` -- `min`/`max` on the element are advisory,
    // not enforced on the value -- so this is reachable by typing. It is
    // finite, so it goes as 100000 and the schema's bound is what refuses it.
    // The point is that the sheet does not clamp it to 100: a rating of 100
    // that nobody gave is worse than a 422.
    const recorded = installFetch((r) =>
      r.method === 'POST' ? RATING_REFUSED : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-rating').setValue('1e5')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body?.rating).toBe(100000)
  })

  it('sends a non-numeric rating as typed', async () => {
    // Converting it to null here would look like a save that quietly cleared
    // the field. One definition of a valid rating, and it is the schema's.
    const recorded = installFetch((r) =>
      r.method === 'POST' ? RATING_REFUSED : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    // A number input refuses letters in a browser -- `setValue('nan')` lands
    // as an empty string, which is why this goes through the binding -- but a
    // paste, an autofill or a stale form can still carry one; the component
    // must not be the thing that decides.
    // `<script setup>` bindings are reachable through `vm` at runtime but are
    // not in the component's public type.
    ;(wrapper.vm as any).form.rating = 'excellent'
    await wrapper.vm.$nextTick()
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)[0].body?.rating).toBe('excellent')
  })

  // ── a refusal ────────────────────────────────────────────────────────────

  it('keeps the sheet open with the input kept and shows the server sentence', async () => {
    installFetch((r) =>
      r.method === 'POST' ? RATING_REFUSED : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-notes').setValue('Flat and thin.')
    await wrapper.find('#taste-rating').setValue('0')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()

    // Not closed, and not saved.
    expect(wrapper.emitted('saved')).toBeUndefined()
    expect(wrapper.emitted('update:open')).toBeUndefined()

    // The server's own sentence, in the action bar where the person who
    // pressed Save is looking.
    const error = wrapper.find('[data-testid="taste-error"]')
    expect(error.exists()).toBe(true)
    expect(error.text()).toContain('greater than or equal to 1')

    // Everything he typed is still in the boxes.
    expect(
      (wrapper.find('#taste-rating').element as HTMLInputElement).value
    ).toBe('0')
    expect(
      (wrapper.find('#taste-notes').element as HTMLTextAreaElement).value
    ).toBe('Flat and thin.')
  })

  it('clears a previous error when the sheet is reopened', async () => {
    installFetch((r) =>
      r.method === 'POST' ? RATING_REFUSED : { status: 200, body: {} }
    )
    const wrapper = await mountSheet(held)

    await wrapper.find('#taste-rating').setValue('101')
    await wrapper.find('[data-testid="taste-save"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="taste-error"]').exists()).toBe(true)

    await wrapper.setProps({ open: false })
    await wrapper.setProps({ open: true })
    await flushPromises()

    expect(wrapper.find('[data-testid="taste-error"]').exists()).toBe(false)
  })

  // ── cancelling ───────────────────────────────────────────────────────────

  it('writes nothing when cancelled', async () => {
    const recorded = installFetch(defaultHandler)
    const wrapper = await mountSheet(held, UNDATED)

    await wrapper.find('#taste-rating').setValue('12')
    await wrapper.find('[data-testid="taste-cancel"]').trigger('click')
    await flushPromises()

    expect(writes(recorded)).toHaveLength(0)
    expect(wrapper.emitted('saved')).toBeUndefined()
    expect(wrapper.emitted('update:open')?.at(-1)).toEqual([false])
  })
})
