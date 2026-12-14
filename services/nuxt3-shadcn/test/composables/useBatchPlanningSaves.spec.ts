import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useApi } from '@/composables/useApi'
import { useToast } from '@/composables/useToast'
import { useBatches } from '@/composables/useBatches'
import { atBrewerTime, restoreClock } from '../utils/brewerClock'
import { specGlobals } from '../utils/specGlobals'

/**
 * What the planning card saves, from the frontend side (#604).
 *
 * 1. An amount typed on the malt or hop card goes to
 *    `PATCH /batches/{id}/ingredients/{kind}/{ingredient_id}`.
 * 2. The target batch size goes to `POST /batches/{id}/scale`, which writes
 *    the amounts and the size together.
 * 3. Neither touches the shared `loading` flag. The batch page swaps its whole
 *    content for a spinner while it is true, which unmounts the planning card:
 *    a save fired by leaving one amount box would take the focus, and whatever
 *    was typed, out of the next one.
 * 4. A phase change carries the brewer's calendar day (item 5).
 */

const answer = (ok: boolean, status: number, body: unknown) =>
  vi.fn().mockResolvedValue({
    ok,
    status,
    statusText: ok ? 'OK' : 'Refused',
    json: () => Promise.resolve(body),
  })

const SAVED = {
  id: 7,
  batch_name: 'Citrus IPA',
  status: 'planning',
  batch_size: 25,
  inventory_hops: [{ id: 12, name: 'Magnum', amount: 30 }],
}

describe('the planning card saves', () => {
  beforeEach(() => {
    useToast().clear()
    specGlobals.clearNuxtState?.()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
    }))
    // The real useApi, so the URLs and bodies below are what the app sends.
    specGlobals.useApi = useApi
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    restoreClock()
    useToast().clear()
  })

  it('saves one amount on one of the batch rows', async () => {
    const fetchMock = answer(true, 200, SAVED)
    vi.stubGlobal('fetch', fetchMock)
    const batches = useBatches()
    batches.currentBatch.value = { ...SAVED, batch_size: 20 } as any

    const result = await batches.saveIngredientAmount(7, 'hops', 12, 30)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/batches/7/ingredients/hops/12')
    expect(init.method).toBe('PATCH')
    expect(JSON.parse(init.body)).toEqual({ amount: 30 })
    expect(result).toEqual({ batch: SAVED, error: null })
    // The page shows what the server saved.
    expect(batches.currentBatch.value).toEqual(SAVED)
  })

  it('scales the amounts and the size in one request', async () => {
    const fetchMock = answer(true, 200, SAVED)
    vi.stubGlobal('fetch', fetchMock)
    const batches = useBatches()
    batches.currentBatch.value = { ...SAVED, batch_size: 20 } as any

    const result = await batches.scale(7, 25)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/batches/7/scale')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ target_batch_size: 25 })
    expect(result.error).toBeNull()
    expect(batches.currentBatch.value?.batch_size).toBe(25)
  })

  it('never shows the page-wide spinner for either', async () => {
    const batches = useBatches()
    const seen: boolean[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async () => {
        seen.push(batches.loading.value)
        return { ok: true, status: 200, statusText: 'OK', json: async () => SAVED }
      })
    )

    await batches.saveIngredientAmount(7, 'fermentables', 3, 5.2)
    await batches.scale(7, 25)

    expect(seen).toEqual([false, false])
    expect(batches.loading.value).toBe(false)
  })

  it('hands a refusal back as the server sentence, without a toast or an error page', async () => {
    vi.stubGlobal(
      'fetch',
      answer(false, 400, {
        detail:
          'This batch has no batch size to scale from. Set its size first, then scale it.',
      })
    )
    const batches = useBatches()
    const before = { ...SAVED, batch_size: 0 }
    batches.currentBatch.value = before as any

    const result = await batches.scale(7, 25)

    expect(result.batch).toBeNull()
    expect(result.error).toContain('no batch size to scale from')
    // The caller words the toast; useApi adding its own would show it twice.
    expect(useToast().toasts.value).toHaveLength(0)
    // The batch page shows a full-screen "Error Loading Batch" for any value
    // of the shared `error`. A refused save is not a failed load.
    expect(batches.error.value).toBeNull()
    expect(batches.currentBatch.value).toEqual(before)
  })

  it('leaves another batch alone when the answer arrives after a page change', async () => {
    vi.stubGlobal('fetch', answer(true, 200, SAVED))
    const batches = useBatches()
    const other = { id: 9, batch_name: 'Stout', batch_size: 19 }
    batches.currentBatch.value = other as any

    await batches.saveIngredientAmount(7, 'hops', 12, 30)

    expect(batches.currentBatch.value).toEqual(other)
  })

  it('sends the brewer calendar day with a phase change', async () => {
    // 00:30 on the 12th in Berlin; the UTC day is still the 11th.
    atBrewerTime()
    const fetchMock = answer(true, 200, { ...SAVED, status: 'conditioning' })
    vi.stubGlobal('fetch', fetchMock)

    await useBatches().updateStatus('7', { status: 'conditioning' })

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/batches/7/status')
    expect(JSON.parse(init.body)).toEqual({
      status: 'conditioning',
      today: '2026-12-12',
    })
  })
})
