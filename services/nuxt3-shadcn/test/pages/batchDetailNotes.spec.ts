/**
 * "Notes" in a batch page's header menu saves a note (#550).
 *
 * It opened `BatchNoteDialog`, whose save the page answered by refetching the
 * batch: the typed note went nowhere. It now opens `BatchAnnotationDialog`
 * (the Brew Log's and the fermentation tracker's note dialog) and saves
 * through `POST /batches/{id}/annotations`; the phase on screen is told to
 * fetch its notes again.
 *
 * The page is mounted shallow over a stubbed `fetch`, so the request asserted
 * is the one the app sends.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount, type VueWrapper } from '@vue/test-utils'
import { useApi } from '@/composables/useApi'
import { useBatches } from '@/composables/useBatches'
import { useToast } from '@/composables/useToast'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import BatchAnnotationDialog from '@/components/batch/BatchAnnotationDialog.vue'
import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import BatchDetailPage from '@/pages/batches/[id]/index.vue'
import { preloadBatchPhases } from '@/components/batch/phaseChunks'
import { specGlobals } from '../utils/specGlobals'

// The page loads its phases as async chunks (#647); have them loaded before
// any test, so none is still loading when the test environment is torn down.
beforeAll(() => preloadBatchPhases())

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

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}))

const BATCH = {
  id: 7,
  batch_name: 'Citrus IPA',
  batch_number: 12,
  status: 'brewing',
  brew_date: '2026-12-06T00:00:00Z',
  recipe: { name: 'Citrus IPA' },
}

type Reply = { status: number; body?: unknown }
let noteReply: Reply
let calls: { method: string; url: string; body: unknown }[] = []

function installFetch() {
  calls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = (init.method || 'GET').toUpperCase()
      calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
      const reply: Reply =
        method === 'GET' && url === '/batches/7'
          ? { status: 200, body: BATCH }
          : method === 'POST' && url === '/batches/7/annotations'
            ? noteReply
            : { status: 200, body: [] }
      return {
        ok: reply.status >= 200 && reply.status < 300,
        status: reply.status,
        statusText: reply.status < 300 ? 'OK' : 'Error',
        json: () => Promise.resolve(reply.body ?? {}),
      }
    })
  )
}

async function mountPage() {
  installFetch()
  const wrapper = shallowMount(BatchDetailPage, { global: { stubs: { KeepAlive: false } } })
  await flushPromises()
  return wrapper
}

const notePosts = () => calls.filter((c) => c.method === 'POST' && c.url === '/batches/7/annotations')

const PAYLOAD = {
  title: 'Mash in at 66 °C',
  kind: 'observation',
  body: 'Strike water 72 °C',
  starts_at: '2026-12-06T08:30:00.000Z',
  ends_at: null as string | null,
  device_id: null as number | null,
}

describe('Notes in the batch header menu (#550)', () => {
  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    useToast().clear()
    noteReply = { status: 201, body: { id: 9, batch_id: 7, ...PAYLOAD, source: 'user' } }
    specGlobals.useApiConfig = vi.fn(() => ({
      apiBaseUrl: '',
      normalizePath: (p: string) => (p.startsWith('/') ? p : `/${p}`),
      buildUrl: (p: string) => p,
    }))
    specGlobals.useApi = useApi
    specGlobals.useBatches = useBatches
    specGlobals.useToast = useToast
    specGlobals.useHead = vi.fn()
    useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
    useState<boolean>('current-user-loaded', () => false).value = true
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    useToast().clear()
  })

  it('opens the note dialog, saves the note through the notes API and refreshes the phase', async () => {
    const wrapper = await mountPage()
    const dialog = () => wrapper.findComponent(BatchAnnotationDialog)
    expect(propOf(dialog(), 'open')).toBe(false)
    expect(propOf(wrapper.findComponent(BatchBrewingPhase), 'notesRevision')).toBe(0)

    wrapper.findComponent(BatchHeader).vm.$emit('open-notes')
    await flushPromises()
    expect(propOf(dialog(), 'open')).toBe(true)

    dialog().vm.$emit('save', PAYLOAD)
    await flushPromises()

    expect(notePosts()).toEqual([{ method: 'POST', url: '/batches/7/annotations', body: PAYLOAD }])
    expect(propOf(dialog(), 'open')).toBe(false)
    expect(propOf(wrapper.findComponent(BatchBrewingPhase), 'notesRevision')).toBe(1)
    expect(useToast().toasts.value.map((t) => t.message)).toContain('Note saved')
  })

  it('keeps the dialog open with the server\'s reason when the note is refused', async () => {
    noteReply = { status: 422, body: { detail: [{ loc: ['body', 'title'], msg: 'String should have at most 120 characters' }] } }
    const wrapper = await mountPage()
    const dialog = () => wrapper.findComponent(BatchAnnotationDialog)

    wrapper.findComponent(BatchHeader).vm.$emit('open-notes')
    await flushPromises()
    dialog().vm.$emit('save', PAYLOAD)
    await flushPromises()

    expect(notePosts()).toHaveLength(1)
    expect(propOf(dialog(), 'open')).toBe(true)
    expect(propOf(dialog(), 'error')).toBe('Title: String should have at most 120 characters')
    expect(propOf(wrapper.findComponent(BatchBrewingPhase), 'notesRevision')).toBe(0)
  })
})
