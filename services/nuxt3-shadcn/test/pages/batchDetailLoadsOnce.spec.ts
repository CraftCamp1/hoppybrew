/**
 * A fermenting batch's page asks for its tracker data and its plan once (#538).
 *
 * They were fetched twice on every load. The page shows a spinner instead of
 * everything else while the shared `useBatches().loading` is true, and
 * `fetchWorkflowHistory` -- run after the batch had loaded and the
 * fermentation phase was on screen -- set it too. The phase was unmounted and
 * mounted again, and its `onMounted` (the plan) and the tracker's (readings,
 * chart data, devices, notes) ran a second time.
 *
 * The page is mounted shallow with the real `useBatches` and `useApi` over a
 * stubbed `fetch`; the fermentation phase and the tracker are real, so every
 * request counted here is one the app sends.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchFermentationPhase from '@/components/batch/BatchFermentationPhase.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

// The page loads its phases as async chunks (#647); have them loaded before
// any test, so none is still loading when the test environment is torn down.
beforeAll(() => preloadBatchPhases())

vi.mock('@/lib/echarts', () => ({ drawChart: vi.fn(() => ({ destroy: vi.fn(), setOption: vi.fn() })) }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  status: 'fermenting',
  fermentation_started_at: '2026-12-07T17:45:00Z',
  recipe: { name: 'Citrus IPA' },
}

let calls: string[] = []

function installFetch() {
  calls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      const path = String(url).replace(/^https?:\/\/[^/]+/, '')
      calls.push(`${method} ${path}`)
      const body: unknown = path === '/batches/7' ? BATCH : []
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: () => Promise.resolve(body),
      }
    })
  )
}

const requestsTo = (pattern: RegExp) => calls.filter((call) => pattern.test(call))

describe('the batch page on load (#538)', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    useToast().clear()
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

  it('fetches the fermentation plan and the tracker data once each', async () => {
    const wrapper = shallowMount(BatchDetailPage, {
      global: {
        stubs: { KeepAlive: false, BatchFermentationPhase: false, FermentationTracker: false },
      },
    })
    await flushPromises()

    // The batch, its tasks and its history were all asked for...
    expect(requestsTo(/^GET \/batches\/7$/)).toHaveLength(1)
    expect(requestsTo(/^GET \/batches\/7\/workflow$/)).toHaveLength(1)
    // ...and the phase on screen is the one that was mounted first.
    expect(wrapper.findComponent(BatchFermentationPhase).exists()).toBe(true)
    expect(wrapper.findComponent(FermentationTracker).exists()).toBe(true)

    const plan = requestsTo(/fermentation\/plan/)
    const readings = requestsTo(/readings(\?|$)/)
    const chart = requestsTo(/chart-data/)
    expect(plan).toHaveLength(1)
    expect(readings).toHaveLength(1)
    expect(chart).toHaveLength(1)
  })

  it('keeps the page on screen while the history loads', async () => {
    const wrapper = shallowMount(BatchDetailPage, {
      global: { stubs: { KeepAlive: false } },
    })
    await flushPromises()

    const loading = useBatches().loading
    expect(loading.value).toBe(false)
    const history = useBatches().fetchWorkflowHistory('7')
    expect(loading.value).toBe(false)
    await history
    expect(wrapper.findComponent(BatchFermentationPhase).exists()).toBe(true)
  })
})
