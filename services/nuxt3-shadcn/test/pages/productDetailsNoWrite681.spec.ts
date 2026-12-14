/**
 * Opening a supplier product sends no write (#681 item 2).
 *
 * The product view sent POST /supplier-products/{id}/refresh-details -- a
 * write that fetches the supplier's page from outside -- on every view where
 * a detail was missing; without network access it answered 400. The view and
 * the edit page now send only GETs, and the view has a Refresh details button
 * that does it on request, with a hint when details are missing.
 *
 * The real pages with the real composables behind a stubbed `fetch`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import ViewPage from '@/pages/products/[id]/index.vue'
import EditPage from '@/pages/products/[id]/edit.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

// Missing an image and a package size, with a Czech description: everything
// that used to trigger the refresh on load.
const PRODUCT = {
  id: 5, supplier_id: 2, name: 'Pilsner', category: 'fermentable', currency: 'EUR', price: 18,
  in_stock: true, match_status: 'matched', product_url: 'https://x.test/5',
  image_url: null as string | null, description: 'Světlý slad', package_size: null as number | null,
}

interface Reply { method: string; path: string; status: number; body?: unknown }
let wrapper: VueWrapper | null = null
let sent: Array<{ method: string; path: string }>
let replies: Reply[]
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

const STUBS = {
  Icon,
  NuxtLink,
  Alert: { template: '<div class="alert"><slot /></div>' },
  AlertTitle: { template: '<div><slot /></div>' },
  AlertDescription: { template: '<div class="alert-description"><slot /></div>' },
}

beforeEach(() => {
  localStorage.clear()
  sent = []
  replies = []
  toast = { success: vi.fn(), error: vi.fn() }
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('useRoute', () => ({ path: '/products/5', query: {}, params: { id: '5' } }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = new URL(String(input))
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, path: url.pathname })
    const i = replies.findIndex((r) => r.method === method && url.pathname === r.path)
    let status = 200
    let body: unknown = []
    if (i >= 0) {
      const reply = replies.splice(i, 1)[0]
      status = reply.status
      body = reply.body ?? null
    } else if (url.pathname === '/api/suppliers') {
      body = { suppliers: [{ id: 2, name: 'Malt House', country_code: 'CZ' }] }
    } else if (url.pathname === '/api/supplier-products/5') {
      body = PRODUCT
    }
    const text = JSON.stringify(body)
    return {
      ok: status < 400, status, statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => body, text: async () => text, clone() { return this },
    }
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const mountPage = async (page: unknown) => {
  wrapper = mount(page as never, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
  await flushPromises()
  return wrapper
}
const refreshButton = (page: VueWrapper) =>
  page.findAll('button').find((b) => b.text().includes('Refresh details'))

describe('the product view (#681)', () => {
  it('sends only GETs when it opens a product with missing details', async () => {
    await mountPage(ViewPage)
    expect(sent.length).toBeGreaterThan(0)
    expect(sent.filter((s) => s.method !== 'GET')).toEqual([])
  })

  it('says details are missing and refreshes them only on the button', async () => {
    const page = await mountPage(ViewPage)
    expect(page.text()).toContain('Some details are missing')
    replies.push({
      method: 'POST', path: '/api/supplier-products/5/refresh-details', status: 200,
      body: { ...PRODUCT, image_url: 'https://x.test/5.jpg', description: 'Pale base malt.', package_size: '25 kg' },
    })
    await refreshButton(page)!.trigger('click')
    await flushPromises()
    expect(sent.filter((s) => s.method === 'POST')).toEqual([
      { method: 'POST', path: '/api/supplier-products/5/refresh-details' },
    ])
    expect(page.text()).toContain('Pale base malt.')
    expect(page.text()).not.toContain('Some details are missing')
    expect(toast.success).toHaveBeenCalledWith('Details refreshed from the supplier’s page')
  })

  it('says why a refresh was refused', async () => {
    const page = await mountPage(ViewPage)
    replies.push({
      method: 'POST', path: '/api/supplier-products/5/refresh-details', status: 502,
      body: { detail: 'Failed to fetch product page (HTTP 503)' },
    })
    await refreshButton(page)!.trigger('click')
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith('Failed to fetch product page (HTTP 503)')
  })
})

describe('the product edit page (#681)', () => {
  it('sends only GETs when it opens', async () => {
    await mountPage(EditPage)
    expect(sent.length).toBeGreaterThan(0)
    expect(sent.filter((s) => s.method !== 'GET')).toEqual([])
  })
})
