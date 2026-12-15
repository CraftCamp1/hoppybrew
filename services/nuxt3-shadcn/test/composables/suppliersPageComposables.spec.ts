/**
 * The Supplier Management page's composables (#66), split out of
 * pages/suppliers.vue: useSuppliersPage (list, dialogs, scrape),
 * useSupplierConfigDialog (Configure Scraper) and useSupplierCsvImport
 * (Import CSV, with the size check before the upload, #554). Each runs inside
 * a tiny host component with `fetch` stubbed, so the requests are the real
 * ones.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { useSuppliersPage } from '@/composables/useSuppliersPage'
import { fileTooLargeMessage, resetUploadLimits } from '@/composables/useUploadLimits'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true },
  { id: 2, name: 'Second Example Shop', website_url: 'https://second-shop.example.com', country_code: 'CZ', currency: 'CZK', is_active: false },
]
const LIMITS = {
  attachment: 100, xml_import: 100, brewfather_import: 100, supplier_import: 10,
  supplier_import_rows: 10, json_body: 100, bulk_import_json: 100,
}

beforeEach(() => {
  sent = []
  replies = []
  resetUploadLimits()
  localStorage.clear()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    const body = init.body instanceof FormData ? init.body : init.body ? JSON.parse(String(init.body)) : null
    sent.push({ method, url, body })
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: url.includes('/api/suppliers') ? { suppliers: SUPPLIERS } : {} }
    const text = JSON.stringify(reply.body ?? null)
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => reply.body ?? null,
      text: async () => text,
      clone() { return this },
    }
  }))
})

afterEach(() => {
  for (const host of hosts) host.unmount()
  hosts = []
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const apiCalls = () => sent.filter((s) => s.url.includes('/api/') || s.url.includes('/upload-limits'))
const mountPage = async () => {
  replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: SUPPLIERS } })
  replies.push({ method: 'GET', path: '/api/supplier-products?limit=1', status: 200, body: { total: 249, unmatched_count: 3, pending_review_count: 7, products: [] } })
  const page = withSetup(() => useSuppliersPage())
  await flushPromises()
  return page
}

describe('useSuppliersPage', () => {
  it('loads the suppliers and the backend product totals on mount', async () => {
    const page = await mountPage()
    expect(apiCalls().slice(0, 2).map((s) => s.url)).toEqual([
      'http://localhost:8000/api/suppliers',
      'http://localhost:8000/api/supplier-products?limit=1',
    ])
    expect(page.suppliers.value.map((s) => s.name)).toEqual(['Example Homebrew Shop', 'Second Example Shop'])
    expect(page.stats.value).toMatchObject({ totalSuppliers: 2, activeSuppliers: 1, totalProducts: 249, pendingReview: 7 })
    expect(page.viewMode.value).toBe('table')
    expect(page.currencyOptions.value[0]).toEqual({ value: 'EUR', label: '€ EUR' })
  })

  it('opens a fresh add form and creates the supplier', async () => {
    const page = await mountPage()
    page.newSupplier.value.name = 'Stale'
    page.openAddDialog()
    expect(page.showAddDialog.value).toBe(true)
    expect(page.newSupplier.value.name).toBe('')
    page.newSupplier.value.name = 'Other Example Shop'
    page.newSupplier.value.website_url = 'https://other-shop.example.com'
    replies.push({ method: 'POST', path: '/api/suppliers', status: 201, body: { id: 3, ...page.newSupplier.value } })
    await page.handleAddSupplier()
    const post = sent.find((s) => s.method === 'POST')!
    expect(post.url).toBe('http://localhost:8000/api/suppliers')
    expect(post.body).toMatchObject({ name: 'Other Example Shop', country_code: 'SK', currency: 'EUR', is_active: true })
    expect(page.showAddDialog.value).toBe(false)
  })

  it('edits a copy of the row and sends it', async () => {
    const page = await mountPage()
    page.openEditDialog(page.suppliers.value[0])
    expect(page.selectedSupplier.value).not.toBe(page.suppliers.value[0])
    page.selectedSupplier.value!.notes = 'Malt'
    replies.push({ method: 'PUT', path: '/api/suppliers/1', status: 200, body: { ...SUPPLIERS[0], notes: 'Malt' } })
    await page.handleUpdateSupplier()
    expect(sent.find((s) => s.method === 'PUT')).toMatchObject({ url: 'http://localhost:8000/api/suppliers/1', body: { name: 'Example Homebrew Shop', notes: 'Malt' } })
    expect(page.showEditDialog.value).toBe(false)
  })

  it('deletes and re-reads the totals', async () => {
    const page = await mountPage()
    page.openDeleteDialog(page.suppliers.value[1])
    expect(page.showDeleteDialog.value).toBe(true)
    sent = []
    replies.push({ method: 'DELETE', path: '/api/suppliers/2', status: 204 })
    await page.handleDeleteSupplier()
    expect(sent.map((s) => `${s.method} ${s.url}`)).toEqual([
      'DELETE http://localhost:8000/api/suppliers/2',
      'GET http://localhost:8000/api/supplier-products?limit=1',
    ])
    expect(page.showDeleteDialog.value).toBe(false)
  })

  it('starts a quick or a full scrape and re-reads the totals', async () => {
    const page = await mountPage()
    sent = []
    const scrape = page.handleScrape(page.suppliers.value[0])
    expect(page.scraping.value).toBe(true)
    await scrape
    await page.handleScrape(page.suppliers.value[0], true)
    const posts = sent.filter((s) => s.method === 'POST')
    expect(posts.map((s) => s.body)).toEqual([
      { max_pages: 1, fetch_details: false },
      { max_pages: null, fetch_details: false },
    ])
    expect(sent.filter((s) => s.url.endsWith('limit=1'))).toHaveLength(2)
    expect(page.scraping.value).toBe(false)
  })
})

describe('useSupplierConfigDialog (through the page)', () => {
  it('loads an existing configuration and updates it', async () => {
    const page = await mountPage()
    replies.push({ method: 'GET', path: '/scraper-config', status: 200, body: { scraper_type: 'sitemap_shop', base_url: 'https://shop.example.com/shop', rate_limit_seconds: 5 } })
    await page.openConfigDialog(page.suppliers.value[0])
    expect(page.configExists.value).toBe(true)
    expect(page.scraperConfig.value.scraper_type).toBe('sitemap_shop')
    page.scraperConfig.value.rate_limit_seconds = 7
    sent = []
    await page.handleSaveConfig()
    expect(sent[0]).toMatchObject({ method: 'PUT', url: 'http://localhost:8000/api/suppliers/1/scraper-config' })
    expect(sent[0].body).toMatchObject({ rate_limit_seconds: 7 })
    expect(sent[1].url).toBe('http://localhost:8000/api/suppliers')
    expect(page.showConfigDialog.value).toBe(false)
  })

  it('starts a supplier without one from the defaults and its website', async () => {
    const page = await mountPage()
    replies.push({ method: 'GET', path: '/scraper-config', status: 404, body: { detail: 'not found' } })
    await page.openConfigDialog(page.suppliers.value[1])
    expect(page.configExists.value).toBe(false)
    expect(page.scraperConfig.value).toMatchObject({ scraper_type: 'generic', base_url: 'https://second-shop.example.com', rate_limit_seconds: 3 })
    expect(page.showConfigDialog.value).toBe(true)
    sent = []
    replies.push({ method: 'POST', path: '/scraper-config', status: 201, body: { id: 9 } })
    await page.handleSaveConfig()
    expect(sent[0]).toMatchObject({ method: 'POST', url: 'http://localhost:8000/api/suppliers/2/scraper-config' })
  })
})

describe('useSupplierCsvImport (through the page)', () => {
  const pick = (content: string) => {
    const input = document.createElement('input')
    input.type = 'file'
    const file = new File([content], 'products.csv', { type: 'text/csv' })
    Object.defineProperty(input, 'files', { value: [file] })
    return { target: input } as unknown as Event
  }

  it('refuses a file past the cap without uploading it', async () => {
    const page = await mountPage()
    page.openImportDialog(page.suppliers.value[0])
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: LIMITS })
    sent = []
    await page.handleImportCsv(pick('name,url\nfar too long for ten bytes'))
    expect(page.importError.value).toBe(fileTooLargeMessage(10))
    expect(sent.filter((s) => s.url.includes('import-csv'))).toEqual([])
    expect(page.importing.value).toBe(false)
  })

  it('uploads a file under the cap and keeps the result', async () => {
    const page = await mountPage()
    page.openImportDialog(page.suppliers.value[0])
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: { ...LIMITS, supplier_import: 1000 } })
    replies.push({ method: 'POST', path: '/import-csv', status: 200, body: { imported: 2, updated: 1, errors: ['row 4: no name'] } })
    await page.handleImportCsv(pick('name,url\n'))
    expect(page.importResult.value).toEqual({ imported: 2, updated: 1, errors: ['row 4: no name'] })
    expect(page.importError.value).toBeNull()
    expect(sent.some((s) => s.method === 'POST' && s.url.endsWith('/api/suppliers/1/import-csv'))).toBe(true)
  })

  it("shows the server's sentence when it refuses the file", async () => {
    const page = await mountPage()
    page.openImportDialog(page.suppliers.value[0])
    replies.push({ method: 'GET', path: '/upload-limits', status: 200, body: { ...LIMITS, supplier_import: 1000 } })
    replies.push({ method: 'POST', path: '/import-csv', status: 400, body: { detail: 'File must be a CSV' } })
    await page.handleImportCsv(pick('name,url\n'))
    expect(page.importError.value).toBe('File must be a CSV')
    expect(page.importResult.value).toBeNull()
  })
})
