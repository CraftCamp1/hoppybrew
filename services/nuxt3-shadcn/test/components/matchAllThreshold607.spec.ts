/**
 * Match All's threshold in the app (#607 item 4).
 *
 * `POST /suppliers/{id}/match-all` links a match scoring at least
 * `auto_link_threshold` (a query parameter, default 90) and leaves those from
 * 60 up to it for review. The app never sent one, so it was always 90. Match
 * All now opens a dialog that asks for it, on Supplier Management and on the
 * product catalog, and the request carries it.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'

import MatchAllDialog from '@/components/suppliers/MatchAllDialog.vue'
import {
  MATCH_ALL_DEFAULT_THRESHOLD,
  parseMatchAllThreshold,
} from '@/composables/supplierPage'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useSuppliersPage } from '@/composables/useSuppliersPage'
import { specGlobals } from '../utils/specGlobals'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true,
  Dialog: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
}

describe('parseMatchAllThreshold', () => {
  it.each([
    [90, 90],
    ['85', 85],
    ['72.5', 72.5],
    ['60', 60],
    ['100', 100],
  ])('takes %j as %j', (typed, expected) => {
    expect(parseMatchAllThreshold(typed)).toBe(expected)
  })

  it.each(['', '  ', 'abc', '59', '101', '-5', null, undefined])(
    'refuses %j: empty, not a number, or outside 60-100',
    (typed) => {
      expect(parseMatchAllThreshold(typed as string)).toBeNull()
    },
  )

  it('defaults to the route\'s own 90', () => {
    expect(MATCH_ALL_DEFAULT_THRESHOLD).toBe(90)
  })
})

describe('MatchAllDialog', () => {
  const mountDialog = (props: Record<string, unknown> = {}) =>
    mount(MatchAllDialog, {
      props: { open: true, supplierName: 'Malt House', matching: false, ...props },
      global: { stubs },
    })
  const runButton = (wrapper: ReturnType<typeof mountDialog>) => wrapper.find('[data-testid="match-all-run"]')

  it('names the supplier and starts at 90', () => {
    const wrapper = mountDialog()
    expect(wrapper.text()).toContain("Malt House's unlinked products")
    expect((wrapper.find('#match-all-threshold').element as HTMLInputElement).value).toBe('90')
    expect(wrapper.text()).toContain('left for you to review')
  })

  it('sends 90 untouched, and closes', async () => {
    const wrapper = mountDialog()
    await runButton(wrapper).trigger('click')
    expect(wrapper.emitted('confirm')).toEqual([[90]])
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('sends the threshold typed, also on Enter', async () => {
    const wrapper = mountDialog()
    await wrapper.find('#match-all-threshold').setValue('80')
    await wrapper.find('form').trigger('submit')
    expect(wrapper.emitted('confirm')).toEqual([[80]])
  })

  it('will not send a threshold outside 60-100 and says why', async () => {
    const wrapper = mountDialog()
    await wrapper.find('#match-all-threshold').setValue('50')
    expect(runButton(wrapper).attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Enter a number from 60 to 100.')
    await wrapper.find('form').trigger('submit')
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('starts at 90 again the next time it opens', async () => {
    const wrapper = mountDialog({ open: false })
    await wrapper.setProps({ open: true })
    await wrapper.find('#match-all-threshold').setValue('75')
    await wrapper.setProps({ open: false })
    await wrapper.setProps({ open: true })
    await nextTick()
    expect((wrapper.find('#match-all-threshold').element as HTMLInputElement).value).toBe('90')
  })

  it('cannot be sent again while a match runs', () => {
    expect(runButton(mountDialog({ matching: true })).attributes('disabled')).toBeDefined()
  })
})

// ---------------------------------------------------------------------------
// The request
// ---------------------------------------------------------------------------

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}
let sent: Array<{ method: string; url: string }>
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }
const SUPPLIERS = [{ id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true }]
const RESULT = { total: 4, matched: 3, auto_linked: 3, needs_review: 0, no_match: 1 }

beforeEach(() => {
  sent = []
  toast = { success: vi.fn(), error: vi.fn() }
  localStorage.clear()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: toast }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url })
    const body: unknown = url.includes('/match-all') ? RESULT : url.includes('/api/suppliers') ? { suppliers: SUPPLIERS } : []
    return {
      ok: true,
      status: 200,
      statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => structuredClone(body),
      text: async () => JSON.stringify(body),
      clone() { return this },
    }
  }))
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: undefined }))
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const matchAllRequests = () => sent.filter((r) => r.method === 'POST' && r.url.includes('/match-all'))

describe('matchAllProducts', () => {
  it('sends the threshold as the auto_link_threshold query parameter', async () => {
    const { matchAllProducts } = useSupplierScraper()
    await expect(matchAllProducts(3, 85)).resolves.toEqual(RESULT)
    const [request] = matchAllRequests()
    expect(new URL(request.url).pathname).toBe('/api/suppliers/3/match-all')
    expect(new URL(request.url).searchParams.get('auto_link_threshold')).toBe('85')
  })

  it('sends none when given none, so the route uses its default', async () => {
    const { matchAllProducts } = useSupplierScraper()
    await matchAllProducts(3)
    expect(new URL(matchAllRequests()[0].url).search).toBe('')
  })
})

describe('Match All on Supplier Management', () => {
  it('opens the dialog first and sends nothing', async () => {
    const page = withSetup(() => useSuppliersPage())
    await flushPromises()
    page.handleMatchAll(page.suppliers.value[0])
    expect(page.showMatchAllDialog.value).toBe(true)
    expect(page.matchAllSupplier.value?.name).toBe('Example Homebrew Shop')
    expect(matchAllRequests()).toEqual([])
  })

  it('runs with the threshold the dialog sent', async () => {
    const page = withSetup(() => useSuppliersPage())
    await flushPromises()
    page.handleMatchAll(page.suppliers.value[0])
    await page.runMatchAll(75)
    const [request] = matchAllRequests()
    expect(new URL(request.url).pathname).toBe('/api/suppliers/1/match-all')
    expect(new URL(request.url).searchParams.get('auto_link_threshold')).toBe('75')
    expect(toast.success).toHaveBeenCalledWith('Checked 4 products: 3 linked, 0 to review, 1 with no match')
    expect(page.matching.value).toBe(false)
  })
})
