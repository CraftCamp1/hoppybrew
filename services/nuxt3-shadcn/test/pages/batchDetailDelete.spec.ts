/**
 * "Delete Batch" in a batch page's own menu deletes the batch (#497).
 *
 * `deleteBatch()` on pages/batches/[id]/index.vue was a TODO: it asked, then
 * went to /batches without sending anything, and the batch was still there.
 * It now takes the batch list's path -- the browser's confirm, then
 * `useBatches().remove`, so `DELETE /batches/{id}` through `useApi` (which
 * toasts a refusal) -- and only then goes back to the list.
 *
 * The page is mounted shallow with the real `useBatches` and `useApi` over a
 * stubbed `fetch`, so the request asserted is the one the app sends.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

// The page loads its phases as async chunks (#647); have them loaded before
// any test, so none is still loading when the test environment is torn down.
beforeAll(() => preloadBatchPhases())

const { push } = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  status: 'conditioning',
  recipe: { name: 'Citrus IPA' },
}

type Reply = { status: number; body?: unknown }

/** Answers by method and path; records every request. */
function installFetch(routes: Record<string, Reply>) {
  const calls: { method: string; url: string }[] = []
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = (init.method || 'GET').toUpperCase()
    calls.push({ method, url })
    const reply = routes[`${method} ${url}`] ?? { status: 200, body: [] }
    return {
      ok: reply.status >= 200 && reply.status < 300,
      status: reply.status,
      statusText: reply.status === 200 ? 'OK' : 'Error',
      json: () => Promise.resolve(reply.body ?? {}),
    }
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

function setRole(role: string | null) {
  useState<unknown>('current-user', () => null).value = role
    ? { id: 1, username: 'u', role, full_name: 'U' }
    : null
  useState<boolean>('current-user-loaded', () => false).value = true
}

async function mountPage(batch = BATCH) {
  installFetchFor(batch)
  const wrapper = shallowMount(BatchDetailPage)
  await flushPromises()
  return wrapper
}

let deleteReply: Reply = { status: 200, body: { message: 'Batch deleted successfully' } }
let calls: { method: string; url: string }[] = []

function installFetchFor(batch: typeof BATCH) {
  calls = installFetch({
    [`GET /batches/${batch.id}`]: { status: 200, body: batch },
    [`DELETE /batches/${batch.id}`]: deleteReply,
  })
}

const deletes = () => calls.filter((call) => call.method === 'DELETE')

describe('Delete Batch on the batch page (#497)', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    useToast().clear()
    deleteReply = { status: 200, body: { message: 'Batch deleted successfully' } }
    push.mockReset()
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    specGlobals.useApi = useApi
    specGlobals.useBatches = useBatches
    specGlobals.useToast = useToast
    specGlobals.useHead = vi.fn()
    setRole('brewer')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    useToast().clear()
  })

  it('asks, sends DELETE /batches/{id}, then goes back to /batches', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = await mountPage()

    wrapper.findComponent(BatchHeader).vm.$emit('delete')
    await flushPromises()

    expect(confirmSpy).toHaveBeenCalledTimes(1)
    expect(confirmSpy.mock.calls[0][0]).toContain('Citrus IPA (batch #12)')
    expect(deletes()).toEqual([{ method: 'DELETE', url: '/batches/7' }])
    expect(push).toHaveBeenCalledWith('/batches')
  })

  it('sends nothing and stays when the brewer says no', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    const wrapper = await mountPage()

    wrapper.findComponent(BatchHeader).vm.$emit('delete')
    await flushPromises()

    expect(deletes()).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })

  it('names a fermenting batch and says it is fermenting before deleting it', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = await mountPage({ ...BATCH, status: 'fermenting' })

    wrapper.findComponent(BatchHeader).vm.$emit('delete')
    await flushPromises()

    const question = confirmSpy.mock.calls[0][0] as string
    expect(question).toContain('"Citrus IPA (batch #12)" is fermenting right now')
    expect(question).toContain('Delete "Citrus IPA (batch #12)" anyway?')
    expect(deletes()).toHaveLength(1)
  })

  it('stays on the batch, with the toast, when the server refuses', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    deleteReply = { status: 500, body: { detail: 'Database is read-only' } }
    const wrapper = await mountPage()

    wrapper.findComponent(BatchHeader).vm.$emit('delete')
    await flushPromises()

    expect(deletes()).toHaveLength(1)
    expect(push).not.toHaveBeenCalled()
    expect(useToast().toasts.value.map((t) => t.message)).toContain(
      'Database is read-only'
    )
    // Not the full-page "Error Loading Batch": the batch is still there.
    expect(wrapper.text()).not.toContain('Error Loading Batch')
    expect(wrapper.findComponent(BatchHeader).exists()).toBe(true)
  })

  it('does nothing for a viewer, even if something emits delete', async () => {
    setRole('viewer')
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = await mountPage()

    wrapper.findComponent(BatchHeader).vm.$emit('delete')
    await flushPromises()

    expect(confirmSpy).not.toHaveBeenCalled()
    expect(deletes()).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })
})
