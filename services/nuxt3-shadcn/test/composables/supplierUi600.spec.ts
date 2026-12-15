/**
 * Supplier Management and the product writes (#600 items 2 and 3), through
 * the composables with `fetch` stubbed, so the requests are the real ones.
 *
 *  2. A refused Match All, a refused product reload after a CSV import with
 *     the Products dialog open, and a refused create / update / delete of a
 *     supplier all set the page-wide `error`, and the page swapped its
 *     supplier list for that alert. Each is now said where the brewer is
 *     looking (a toast, or the Products dialog), and the list stays.
 *  3. `useSupplierScraper`'s `updateProduct` and `deleteProduct` set the
 *     shared `loading` and `error` and resolved null / false on a refusal.
 *     They now reject with the server's sentence and touch no shared state.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { ApiError } from '@/composables/useApi'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useSuppliersPage } from '@/composables/useSuppliersPage'
import { specGlobals } from '../utils/specGlobals'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
interface Reply { method: string; path: string; status: number; body?: unknown; hold?: Promise<void> }
let sent: Sent[]
let replies: Reply[]
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true },
  { id: 2, name: 'Malt House', website_url: 'https://malt.example', country_code: 'CZ', currency: 'EUR', is_active: true },
]

beforeEach(() => {
  sent = []
  replies = []
  toast = { success: vi.fn(), error: vi.fn() }
  localStorage.clear()
  specGlobals.useNuxtApp = vi.fn(() => ({ $toast: toast }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : init.body ?? null
    sent.push({ method, url, body })
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0 ? replies.splice(i, 1)[0] : { status: 200, body: url.includes('/api/suppliers') ? { suppliers: SUPPLIERS } : [] as unknown[] }
    if ((reply as Reply).hold) await (reply as Reply).hold
    const text = JSON.stringify(reply.body ?? null)
    return {
      ok: reply.status < 400,
      status: reply.status,
      statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      // A copy, as a real response is: the page changes the rows it was given.
      json: async () => structuredClone(reply.body ?? null),
      text: async () => text,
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

const loadSuppliers = async () => {
  replies.push({ method: 'GET', path: '/api/suppliers', status: 200, body: { suppliers: SUPPLIERS } })
  replies.push({ method: 'GET', path: '/api/supplier-products?limit=1', status: 200, body: { total: 249, products: [] } })
  const page = withSetup(() => useSuppliersPage())
  await flushPromises()
  return page
}

/** The page still shows its supplier list: no alert, nothing loading, the rows there. */
const expectListStays = (page: Awaited<ReturnType<typeof loadSuppliers>>) => {
  expect(page.error.value).toBeNull()
  expect(page.loading.value).toBe(false)
  expect(page.suppliers.value.map((s) => s.name)).toEqual(['Example Homebrew Shop', 'Malt House'])
}

// ---------------------------------------------------------------------------
// Match All
// ---------------------------------------------------------------------------

describe('Match All on Supplier Management (#600 item 2)', () => {
  it('is a toast when it is refused, and the supplier list stays', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'POST', path: '/api/suppliers/1/match-all', status: 403, body: { detail: 'Viewers cannot match products' } })
    page.handleMatchAll(page.suppliers.value[0])
    await page.runMatchAll(90)
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot match products')
    expectListStays(page)
    expect(page.matching.value).toBe(false)
  })

  it('says what it matched, and reloads the open Products dialog', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [] })
    await page.openProductsDialog(page.suppliers.value[0])
    sent = []
    replies.push({ method: 'POST', path: '/api/suppliers/1/match-all', status: 200, body: { total: 12, matched: 8, auto_linked: 5, needs_review: 3, no_match: 4 } })
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [{ id: 5, supplier_id: 1, name: 'Pilsner Malt' }] })
    page.handleMatchAll(page.suppliers.value[0])
    await page.runMatchAll(90)
    expect(toast.success).toHaveBeenCalledWith('Checked 12 products: 5 linked, 3 to review, 4 with no match')
    expect(page.products.value.map((p) => p.name)).toEqual(['Pilsner Malt'])
    expectListStays(page)
  })

  it('words one product in the singular', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'POST', path: '/api/suppliers/1/match-all', status: 200, body: { total: 1, matched: 1, auto_linked: 1, needs_review: 0, no_match: 0 } })
    page.handleMatchAll(page.suppliers.value[0])
    await page.runMatchAll(90)
    expect(toast.success).toHaveBeenCalledWith('Checked 1 product: 1 linked, 0 to review, 0 with no match')
  })
})

// ---------------------------------------------------------------------------
// CSV import with the Products dialog open
// ---------------------------------------------------------------------------

describe('a CSV import with the Products dialog open (#600 item 2)', () => {
  const importFile = async (page: Awaited<ReturnType<typeof loadSuppliers>>) => {
    page.openImportDialog(page.suppliers.value[0])
    replies.push({ method: 'POST', path: '/api/suppliers/1/import-csv', status: 200, body: { imported: 3, updated: 0, errors: [] } })
    const file = new File(['name,url\n'], 'p.csv', { type: 'text/csv' })
    const input = { files: [file], value: 'p.csv' }
    await page.handleImportCsv({ target: input } as unknown as Event)
    await flushPromises()
  }

  it('says a refused reload in the dialog, and the supplier list stays', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [] })
    await page.openProductsDialog(page.suppliers.value[0])
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 500, body: { detail: 'Internal Server Error' } })
    await importFile(page)
    expect(page.importResult.value).toEqual({ imported: 3, updated: 0, errors: [] })
    expect(page.productsError.value).toBe('Internal Server Error')
    expectListStays(page)
  })

  it('reloads the dialog’s products when it can', async () => {
    const page = await loadSuppliers()
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [] })
    await page.openProductsDialog(page.suppliers.value[0])
    replies.push({ method: 'GET', path: '/api/suppliers/1/products', status: 200, body: [{ id: 7, supplier_id: 1, name: 'Vienna' }] })
    await importFile(page)
    expect(page.products.value.map((p) => p.name)).toEqual(['Vienna'])
    expect(page.productsError.value).toBeNull()
  })
})

// ---------------------------------------------------------------------------
// Supplier create / update / delete
// ---------------------------------------------------------------------------

describe('a refused supplier write (#600 item 2)', () => {
  it('Add Supplier: a toast, the dialog stays open, the list stays', async () => {
    const page = await loadSuppliers()
    page.openAddDialog()
    page.newSupplier.value.name = 'Example Homebrew Shop'
    replies.push({ method: 'POST', path: '/api/suppliers', status: 400, body: { detail: 'A supplier named Example Homebrew Shop already exists' } })
    await page.handleAddSupplier()
    expect(toast.error).toHaveBeenCalledWith('A supplier named Example Homebrew Shop already exists')
    expect(page.showAddDialog.value).toBe(true)
    expectListStays(page)
  })

  it('Add Supplier: closes and lists the new supplier when it is saved', async () => {
    const page = await loadSuppliers()
    page.openAddDialog()
    page.newSupplier.value.name = 'Other Example Shop'
    replies.push({ method: 'POST', path: '/api/suppliers', status: 201, body: { ...SUPPLIERS[0], id: 3, name: 'Other Example Shop' } })
    await page.handleAddSupplier()
    expect(page.showAddDialog.value).toBe(false)
    expect(page.suppliers.value.map((s) => s.name)).toEqual(['Example Homebrew Shop', 'Malt House', 'Other Example Shop'])
    expect(toast.error).not.toHaveBeenCalled()
  })

  it('Edit Supplier: a toast, the dialog stays open, the list stays', async () => {
    const page = await loadSuppliers()
    page.openEditDialog(page.suppliers.value[0])
    replies.push({ method: 'PUT', path: '/api/suppliers/1', status: 403, body: { detail: 'Viewers cannot change suppliers' } })
    await page.handleUpdateSupplier()
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot change suppliers')
    expect(page.showEditDialog.value).toBe(true)
    expectListStays(page)
  })

  it('Edit Supplier: closes and shows the saved row', async () => {
    const page = await loadSuppliers()
    page.openEditDialog(page.suppliers.value[0])
    page.selectedSupplier.value!.name = 'Example Homebrew Shop SK'
    replies.push({ method: 'PUT', path: '/api/suppliers/1', status: 200, body: { ...SUPPLIERS[0], name: 'Example Homebrew Shop SK' } })
    await page.handleUpdateSupplier()
    expect(page.showEditDialog.value).toBe(false)
    expect(page.suppliers.value[0].name).toBe('Example Homebrew Shop SK')
  })

  // The confirmation closes itself on Delete (an AlertDialogAction), so only
  // the toast and the list are checked.
  it('Delete Supplier: a toast, and the list stays with the supplier in it', async () => {
    const page = await loadSuppliers()
    page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'DELETE', path: '/api/suppliers/1', status: 409, body: { detail: 'Example Homebrew Shop has orders on the shopping list' } })
    await page.handleDeleteSupplier()
    expect(toast.error).toHaveBeenCalledWith('Example Homebrew Shop has orders on the shopping list')
    expectListStays(page)
  })

  it('Delete Supplier: closes and takes the row away', async () => {
    const page = await loadSuppliers()
    page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'DELETE', path: '/api/suppliers/1', status: 204 })
    await page.handleDeleteSupplier()
    expect(page.showDeleteDialog.value).toBe(false)
    expect(page.suppliers.value.map((s) => s.name)).toEqual(['Malt House'])
  })
})

// ---------------------------------------------------------------------------
// useSupplierScraper's product writes
// ---------------------------------------------------------------------------

describe('updateProduct and deleteProduct (#600 item 3)', () => {
  it('updateProduct rejects a refusal with the server’s sentence and leaves loading / error alone', async () => {
    const scraper = withSetup(() => useSupplierScraper())
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 422, body: { detail: 'Price must be positive' } })
    const saving = scraper.updateProduct(5, { price: -1 })
    expect(scraper.loading.value).toBe(false)
    await expect(saving).rejects.toBeInstanceOf(ApiError)
    await expect(saving).rejects.toThrow('Price must be positive')
    expect(scraper.error.value).toBeNull()
    expect(scraper.loading.value).toBe(false)
  })

  it('updateProduct resolves the saved product and updates the list', async () => {
    const scraper = withSetup(() => useSupplierScraper())
    scraper.products.value = [{ id: 5, name: 'Pils' } as never]
    replies.push({ method: 'PUT', path: '/api/supplier-products/5', status: 200, body: { id: 5, name: 'Pilsner' } })
    await expect(scraper.updateProduct(5, { name: 'Pilsner' })).resolves.toEqual({ id: 5, name: 'Pilsner' })
    expect(scraper.products.value[0].name).toBe('Pilsner')
  })

  it('deleteProduct rejects a refusal and keeps the product in the list', async () => {
    const scraper = withSetup(() => useSupplierScraper())
    scraper.products.value = [{ id: 5, name: 'Pils' } as never]
    replies.push({ method: 'DELETE', path: '/api/supplier-products/5', status: 403, body: { detail: 'Viewers cannot delete products' } })
    const deleting = scraper.deleteProduct(5)
    expect(scraper.loading.value).toBe(false)
    await expect(deleting).rejects.toThrow('Viewers cannot delete products')
    expect(scraper.error.value).toBeNull()
    expect(scraper.products.value).toHaveLength(1)
  })

  it('deleteProduct takes the product out of the list when it is deleted', async () => {
    const scraper = withSetup(() => useSupplierScraper())
    scraper.products.value = [{ id: 5, name: 'Pils' } as never]
    replies.push({ method: 'DELETE', path: '/api/supplier-products/5', status: 204 })
    await expect(scraper.deleteProduct(5)).resolves.toBeUndefined()
    expect(scraper.products.value).toHaveLength(0)
  })
})
