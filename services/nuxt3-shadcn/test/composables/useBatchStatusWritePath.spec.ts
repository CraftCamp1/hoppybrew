import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import { useBatches } from '@/composables/useBatches'
import { specGlobals } from '../utils/specGlobals'

/**
 * The status write path, from the frontend side (#399).
 *
 * `PUT /batches/{id}` now refuses `status` with a 422, so the only remaining
 * route for a phase change is `PUT /batches/{id}/status`. Three things are
 * worth holding down here rather than reading:
 *
 * 1. `updateStatus` hits the validated endpoint, and `update` is not a way
 *    round it.
 * 2. `updateStatus` returns a `Ref` for `error`, which is why the old
 *    `if (result.error)` in the batch page took the failure branch on every
 *    successful call. The shape is asserted so that reading `.value` stays
 *    obviously necessary.
 * 3. The refusal reaches a caller as the server's own sentence, once -- not
 *    twice, and not as `[object Object]`.
 */

const ok = (body: unknown) =>
  vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve(body),
  })

const refused = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue({
    ok: false,
    status,
    statusText: 'Bad Request',
    json: () => Promise.resolve(body),
  })

const BATCH = { id: '7', batch_name: 'Citrus IPA', status: 'conditioning' }

describe('the batch status write path', () => {
  beforeEach(() => {
    useToast().clear()
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    }))
    // The real useApi, so the URLs and the error unwrapping asserted below are
    // the ones the app really performs.
    specGlobals.useApi = useApi
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    useToast().clear()
  })

  it('sends a phase change to the validated status endpoint', async () => {
    const fetchMock = ok(BATCH)
    vi.stubGlobal('fetch', fetchMock)

    await useBatches().updateStatus('7', { status: 'packaging' })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][0]).toBe('/batches/7/status')
    expect(fetchMock.mock.calls[0][1].method).toBe('PUT')
  })

  it('returns error as a ref, so a caller has to read .value', async () => {
    vi.stubGlobal('fetch', ok(BATCH))

    const result = await useBatches().updateStatus('7', { status: 'packaging' })

    // The bug this encodes: `if (result.error)` is true here, on a successful
    // call, because a Ref is an object.
    expect(result.error).toBeTruthy()
    expect(result.error.value).toBeNull()
  })

  it("surfaces the server's own explanation of a refused transition", async () => {
    vi.stubGlobal(
      'fetch',
      refused(400, {
        detail:
          'Invalid status transition from fermenting to packaging. ' +
          'Valid transitions: planning, brewing, conditioning, archived',
      })
    )

    const result = await useBatches().updateStatus('7', { status: 'packaging' })

    expect(result.error.value).toContain('fermenting to packaging')
    expect(result.error.value).toContain('conditioning')
    expect(result.error.value).not.toContain('[object Object]')
  })

  it('leaves the toast to the caller, so a refusal is not shown twice', async () => {
    vi.stubGlobal('fetch', refused(400, { detail: 'Invalid status transition' }))

    await useBatches().updateStatus('7', { status: 'packaging' })

    // `BatchStatusUpdate.vue` renders this inline and the batch detail page
    // raises its own toast; useApi toasting as well put the same sentence on
    // screen twice in the status dialog.
    expect(useToast().toasts.value).toHaveLength(0)
  })

  it('unwraps a 422 from the refused PUT /batches/{id} path', async () => {
    vi.stubGlobal(
      'fetch',
      refused(422, {
        detail: [
          {
            loc: ['body', 'status'],
            msg:
              'Value error, status cannot be set through PUT /batches/{id}. ' +
              'Use PUT /batches/{id}/status, which validates the transition ' +
              'and records it in the workflow history.',
          },
        ],
      })
    )

    const result = await useBatches().update('7', { status: 'packaging' } as any)

    // Pydantic's "Value error, " prefix is for a stack trace, not a brewer.
    expect(result.error).not.toContain('Value error,')
    expect(result.error).toContain('PUT /batches/{id}/status')
  })
})
