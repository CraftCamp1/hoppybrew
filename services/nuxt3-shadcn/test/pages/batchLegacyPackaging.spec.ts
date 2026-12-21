/**
 * A batch still in the legacy `packaging` status (2.3.0).
 *
 * Packaging is no longer a phase: kegging or bottling is the step from
 * fermentation into conditioning, and migration 0096 moved every batch in
 * `packaging` to conditioning. One that arrives later (an old import, a
 * duplicated batch) is shown on the conditioning page, where -- with no
 * packaging record -- the prompt asks how it was packaged. Finish there moves
 * a recorded batch to complete through the status route.
 *
 * Replaces the #664 dead-end spec: the packaged page it covered is gone.
 *
 * Mounted shallow with the real `useBatches` and `useApi` over a stubbed
 * `fetch`, as `batchDetailSaves.spec.ts` does, so the request asserted is the
 * one the app sends.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

beforeAll(() => preloadBatchPhases())

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

/** In the legacy packaging status, never packaged through the form. */
const STUCK = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  batch_size: 20,
  brew_date: '2026-11-01T09:00:00',
  status: 'packaging',
  packaging_date: null as string | null,
  recipe: { name: 'Citrus IPA' },
}

interface Call { method: string; url: string; body: unknown }
let calls: Call[] = []
let routes: Record<string, { status: number; body?: unknown }> = {}

function installFetch() {
  calls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      const path = String(url).replace(/^https?:\/\/[^/]+/, '')
      calls.push({ method, url: path, body: init.body ? JSON.parse(String(init.body)) : undefined })
      const reply = routes[`${method} ${path}`] ?? { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: reply.status === 200 ? 'OK' : 'Error',
        json: () => Promise.resolve(reply.body ?? {}),
      }
    })
  )
}

describe('a batch in the legacy packaging status', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    useToast().clear()
    routes = {}
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    specGlobals.useApi = useApi
    specGlobals.useBatches = useBatches
    specGlobals.useToast = useToast
    specGlobals.useHead = vi.fn()
    useState<unknown>('current-user', () => null).value = {
      id: 1, username: 'u', role: 'brewer', full_name: 'U',
    }
    useState<boolean>('current-user-loaded', () => false).value = true
    installFetch()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    useToast().clear()
  })

  it('is shown on the conditioning page', async () => {
    routes['GET /batches/7'] = { status: 200, body: STUCK }
    const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
    await flushPromises()
    expect(wrapper.findComponent(BatchConditioningPhase).exists()).toBe(true)
  })

  it('Finish on the conditioning page moves a recorded batch to complete', async () => {
    const recorded = { ...STUCK, status: 'conditioning', packaging_date: '2026-11-20' }
    routes['GET /batches/7'] = { status: 200, body: recorded }
    const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
    await flushPromises()

    routes['PUT /batches/7/status'] = { status: 200, body: { ...recorded, status: 'complete' } }
    routes['GET /batches/7'] = { status: 200, body: { ...recorded, status: 'complete' } }
    wrapper.findComponent(BatchConditioningPhase).vm.$emit('complete-batch')
    await flushPromises()

    const moves = calls.filter((c) => c.method === 'PUT' && c.url === '/batches/7/status')
    expect(moves).toHaveLength(1)
    expect(moves[0].body).toMatchObject({ status: 'complete' })
  })
})
