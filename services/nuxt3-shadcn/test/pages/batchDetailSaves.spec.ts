/**
 * Saving on the batch page keeps the page on screen (#628, #636, #637).
 *
 * Every `update-batch` save -- a name, a note, a profile -- set the shared
 * `useBatches().loading`, and the page swaps everything for its spinner while
 * that is true: the planning card was unmounted and mounted again, losing the
 * focus and whatever was half typed, and the Edit Batch Details dialog was
 * unmounted in the middle of closing, which left `pointer-events: none` on
 * `<body>` (#636). A refused save left the shared `error` set, which the page
 * renders as "Error Loading Batch" over a batch that was still there.
 *
 * The page is mounted shallow with the real `useBatches` and `useApi` over a
 * stubbed `fetch`, so the requests asserted are the ones the app sends. The
 * spinner and the error card are found by test id: a shallow mount stubs the
 * Card that holds their text.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BatchEditDialog from '@/components/batch/BatchEditDialog.vue'
import BatchPlanningPhase from '@/components/batch/BatchPlanningPhase.vue'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

// The page loads its phases as async chunks (#647); have them loaded before
// any test, so none is still loading when the test environment is torn down.
beforeAll(() => preloadBatchPhases())

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  batch_size: 20,
  brewer: 'Sam',
  brew_date: '2026-12-01T09:00:00',
  status: 'planning',
  recipe: { name: 'Citrus IPA' },
}

type Reply = { status: number; body?: unknown } | (() => Promise<{ status: number; body?: unknown }>)

interface Call { method: string; url: string; body: unknown }
let calls: Call[] = []
let routes: Record<string, Reply> = {}

function installFetch() {
  calls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      const path = String(url).replace(/^https?:\/\/[^/]+/, '')
      calls.push({ method, url: path, body: init.body ? JSON.parse(String(init.body)) : undefined })
      const route = routes[`${method} ${path}`]
      const reply = typeof route === 'function' ? await route() : route ?? { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: reply.status === 200 ? 'OK' : 'Error',
        json: () => Promise.resolve(reply.body ?? {}),
      }
    })
  )
}

/** A reply that waits until `release()` is called. */
function held(reply: { status: number; body?: unknown }) {
  let release!: () => void
  const gate = new Promise<void>((resolve) => { release = resolve })
  return { route: async () => { await gate; return reply }, release }
}

const sent = (method: string, url: string) =>
  calls.filter((call) => call.method === method && call.url === url)

async function mountPage(batch: Record<string, unknown> = BATCH) {
  routes[`GET /batches/${batch.id}`] = { status: 200, body: batch }
  const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
  await flushPromises()
  return wrapper
}

/**
 * A prop the page passed to a child. The phases and dialogs are async
 * components (#647), whose shallow stubs declare no props: what the page
 * passed arrives as attributes, under the name the template used.
 */
const propOf = (child: VueWrapper<any>, name: string): any => {
  const attrs = child.vm.$attrs as Record<string, unknown>
  const kebab = name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)
  return (child.props() as Record<string, unknown>)[name] ?? attrs[name] ?? attrs[kebab]
}

const planningUid = (wrapper: VueWrapper) => wrapper.findComponent(BatchPlanningPhase).vm.$.uid

describe('saving on the batch page (#628, #636)', () => {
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

  it('keeps the planning card mounted while a planning-card save is in flight', async () => {
    const wrapper = await mountPage()
    const before = planningUid(wrapper)
    const put = held({ status: 200, body: { ...BATCH, batch_name: 'Citrus IPA v2' } })
    routes['PUT /batches/7'] = put.route

    wrapper.findComponent(BatchPlanningPhase).vm.$emit('update-batch', { batch_name: 'Citrus IPA v2' })
    await flushPromises()

    expect(sent('PUT', '/batches/7')).toHaveLength(1)
    expect(wrapper.find('[data-testid="batch-loading"]').exists()).toBe(false)
    expect(planningUid(wrapper)).toBe(before)

    put.release()
    await flushPromises()

    expect(planningUid(wrapper)).toBe(before)
    expect(propOf(wrapper.findComponent(BatchPlanningPhase), 'batch').batch_name).toBe('Citrus IPA v2')
  })

  it('stays on the batch, with the server reason in a toast, when a save is refused', async () => {
    routes['PUT /batches/7'] = { status: 403, body: { detail: 'Viewers cannot change batches' } }
    const wrapper = await mountPage()

    wrapper.findComponent(BatchPlanningPhase).vm.$emit('update-batch', { notes: 'x' })
    await flushPromises()

    expect(wrapper.find('[data-testid="batch-load-error"]').exists()).toBe(false)
    expect(wrapper.findComponent(BatchPlanningPhase).exists()).toBe(true)
    expect(useToast().toasts.value.map((t) => t.message)).toContain('Viewers cannot change batches')
  })

  it('refetches a batch on screen without the spinner', async () => {
    const wrapper = await mountPage()
    const before = planningUid(wrapper)
    const get = held({ status: 200, body: { ...BATCH, batch_name: 'Refetched' } })
    routes['GET /batches/7'] = get.route

    wrapper.findComponent(BatchPlanningPhase).vm.$emit('refetch')
    await flushPromises()
    expect(wrapper.find('[data-testid="batch-loading"]').exists()).toBe(false)
    expect(planningUid(wrapper)).toBe(before)

    get.release()
    await flushPromises()
    expect(propOf(wrapper.findComponent(BatchPlanningPhase), 'batch').batch_name).toBe('Refetched')
  })

  it('shows the error card only when the batch itself could not be loaded', async () => {
    routes['GET /batches/7'] = { status: 404, body: { detail: 'Batch not found' } }
    const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
    await flushPromises()
    expect(wrapper.find('[data-testid="batch-load-error"]').exists()).toBe(true)
  })
})

describe('Edit Batch Details on the batch page (#636, #628)', () => {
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

  async function openDialog(batch: Record<string, unknown> = BATCH) {
    const wrapper = await mountPage(batch)
    wrapper.findComponent(BatchHeader).vm.$emit('edit')
    await flushPromises()
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'open')).toBe(true)
    return wrapper
  }

  it('keeps the dialog mounted through the save, then closes it', async () => {
    const wrapper = await openDialog()
    const dialogUid = wrapper.findComponent(BatchEditDialog).vm.$.uid
    const put = held({ status: 200, body: { ...BATCH, brewer: 'Alex' } })
    routes['PUT /batches/7'] = put.route

    wrapper.findComponent(BatchEditDialog).vm.$emit('save', { batch_name: 'Citrus IPA', brewer: 'Alex', batch_size: 20 })
    await flushPromises()

    // In flight: the page and the dialog are still there (the spinner used to
    // replace both, and the dialog never ran its close).
    expect(wrapper.find('[data-testid="batch-loading"]').exists()).toBe(false)
    expect(wrapper.findComponent(BatchEditDialog).vm.$.uid).toBe(dialogUid)
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'busy')).toBe(true)

    put.release()
    await flushPromises()

    expect(wrapper.findComponent(BatchEditDialog).vm.$.uid).toBe(dialogUid)
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'open')).toBe(false)
    expect(propOf(wrapper.findComponent(BatchPlanningPhase), 'batch').brewer).toBe('Alex')
    // The size did not change, so nothing was scaled and it was not sent.
    expect(sent('POST', '/batches/7/scale')).toHaveLength(0)
    expect(sent('PUT', '/batches/7')[0].body).toEqual({ batch_name: 'Citrus IPA', brewer: 'Alex' })
  })

  it('scales the batch when the size changes, then saves the rest', async () => {
    routes['POST /batches/7/scale'] = { status: 200, body: { ...BATCH, batch_size: 25 } }
    routes['PUT /batches/7'] = { status: 200, body: { ...BATCH, batch_size: 25, brewer: 'Alex' } }
    const wrapper = await openDialog()

    wrapper.findComponent(BatchEditDialog).vm.$emit('save', { batch_name: 'Citrus IPA', brewer: 'Alex', batch_size: 25 })
    await flushPromises()

    expect(sent('POST', '/batches/7/scale').map((c) => c.body)).toEqual([{ target_batch_size: 25 }])
    const puts = sent('PUT', '/batches/7')
    expect(puts).toHaveLength(1)
    expect(puts[0].body).toEqual({ batch_name: 'Citrus IPA', brewer: 'Alex' })
    const order = calls.filter((c) => c.method !== 'GET').map((c) => `${c.method} ${c.url}`)
    expect(order).toEqual(['POST /batches/7/scale', 'PUT /batches/7'])
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'open')).toBe(false)
  })

  it('sets the size alone on a batch that has none to scale from', async () => {
    routes['PUT /batches/7'] = { status: 200, body: { ...BATCH, batch_size: 20 } }
    const wrapper = await openDialog({ ...BATCH, batch_size: 0 })

    wrapper.findComponent(BatchEditDialog).vm.$emit('save', { batch_name: 'Citrus IPA', brewer: 'Sam', batch_size: 20 })
    await flushPromises()

    expect(sent('POST', '/batches/7/scale')).toHaveLength(0)
    expect(sent('PUT', '/batches/7')[0].body).toEqual({ batch_name: 'Citrus IPA', brewer: 'Sam', batch_size: 20 })
  })

  it('keeps the dialog open, and saves nothing else, when the scale is refused', async () => {
    routes['POST /batches/7/scale'] = { status: 400, body: { detail: 'Not today' } }
    const wrapper = await openDialog()

    wrapper.findComponent(BatchEditDialog).vm.$emit('save', { batch_name: 'Citrus IPA', brewer: 'Sam', batch_size: 25 })
    await flushPromises()

    expect(sent('PUT', '/batches/7')).toHaveLength(0)
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'open')).toBe(true)
    expect(propOf(wrapper.findComponent(BatchEditDialog), 'busy')).toBe(false)
    expect(wrapper.find('[data-testid="batch-load-error"]').exists()).toBe(false)
    expect(useToast().toasts.value.map((t) => t.message).join(' ')).toContain('Not today')
  })

  it('keeps the dialog open when the save is refused', async () => {
    routes['PUT /batches/7'] = { status: 422, body: { detail: 'Batch name is too long' } }
    const wrapper = await openDialog()

    wrapper.findComponent(BatchEditDialog).vm.$emit('save', { batch_name: 'x'.repeat(300), brewer: 'Sam', batch_size: 20 })
    await flushPromises()

    expect(propOf(wrapper.findComponent(BatchEditDialog), 'open')).toBe(true)
    expect(wrapper.find('[data-testid="batch-load-error"]').exists()).toBe(false)
    expect(useToast().toasts.value.map((t) => t.message)).toContain('Batch name is too long')
  })
})

describe('the header menu and the phase handlers (#637)', () => {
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
    document.getElementById('batch-brew-schedule')?.remove()
  })

  it('"Schedule" shows the Brew Schedule: the planning phase, scrolled to the card', async () => {
    const wrapper = await mountPage({ ...BATCH, status: 'fermenting' })
    expect(wrapper.findComponent(BatchPlanningPhase).exists()).toBe(false)
    const card = document.createElement('div')
    card.id = 'batch-brew-schedule'
    card.scrollIntoView = vi.fn()
    document.body.appendChild(card)

    wrapper.findComponent(BatchHeader).vm.$emit('open-schedule')
    await flushPromises()

    expect(wrapper.findComponent(BatchPlanningPhase).exists()).toBe(true)
    expect(card.scrollIntoView).toHaveBeenCalled()
  })

  it('reloads the history after packaging (the transition wrote a row), not after a conditioning save', async () => {
    const wrapper = await mountPage({ ...BATCH, status: 'conditioning' })
    const history = () => sent('GET', '/batches/7/workflow').length
    const tasks = () => sent('GET', '/batches/7/tasks').length
    const before = { history: history(), tasks: tasks() }

    wrapper.findComponent(BatchConditioningPhase).vm.$emit('conditioning-saved')
    await flushPromises()
    expect(history()).toBe(before.history)
    expect(tasks()).toBe(before.tasks + 1)

    wrapper.findComponent(BatchConditioningPhase).vm.$emit('packaged')
    await flushPromises()
    expect(history()).toBe(before.history + 1)
    expect(tasks()).toBe(before.tasks + 2)
  })
})
