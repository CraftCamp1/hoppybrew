/**
 * A batch in packaging with no packaging record can reach complete (#664).
 *
 * Since #640 the server refuses `complete` for a batch with no packaging
 * record, and Package Beer (`POST /batches/{id}/package`) only works from
 * conditioning. The packaged card's "Go to Conditioning" only switched the
 * phase being viewed, so the batch stayed in packaging and the conditioning
 * card said there was nothing to package. Its "Back to conditioning" now moves
 * the batch, through the status route that allows packaging -> conditioning,
 * and the page follows it to the phase where Package Beer is.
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
import BatchPackagedPhase from '@/components/batch/BatchPackagedPhase.vue'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

beforeAll(() => preloadBatchPhases())

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

/** In packaging, but never packaged through the form: no packaging date. */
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

describe('a packaging batch with no packaging record (#664)', () => {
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

  it('"Back to conditioning" moves the batch, and the page shows Conditioning', async () => {
    routes['GET /batches/7'] = { status: 200, body: STUCK }
    const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
    await flushPromises()
    expect(wrapper.findComponent(BatchPackagedPhase).exists()).toBe(true)

    routes['PUT /batches/7/status'] = { status: 200, body: { ...STUCK, status: 'conditioning' } }
    routes['GET /batches/7'] = { status: 200, body: { ...STUCK, status: 'conditioning' } }
    wrapper.findComponent(BatchPackagedPhase).vm.$emit('back-to-conditioning')
    await flushPromises()

    const moves = calls.filter((c) => c.method === 'PUT' && c.url === '/batches/7/status')
    expect(moves).toHaveLength(1)
    expect(moves[0].body).toMatchObject({ status: 'conditioning' })
    expect(wrapper.findComponent(BatchConditioningPhase).exists()).toBe(true)
    expect(wrapper.findComponent(BatchPackagedPhase).exists()).toBe(false)
  })
})
