/**
 * Deleting a supplier whose products have price history (#681).
 *
 * The delete was a 500 and the page said "Error deleting supplier". Price
 * history cannot be scraped again, so the server now refuses such a delete
 * with a 409 unless it carries `delete_price_history=true`, and Supplier
 * Management asks first: opening Delete reads what the delete would take
 * (GET /suppliers/{id}/delete-impact), the dialog names the counts and offers
 * Deactivate instead, and only a Delete confirmed against those counts sends
 * the flag.
 *
 * useSuppliersPage inside a tiny host with `fetch` stubbed, and the dialog
 * mounted on its own.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import SupplierDeleteDialog from '@/components/suppliers/SupplierDeleteDialog.vue'
import { useSuppliersPage } from '@/composables/useSuppliersPage'
import { supplierDeleteSummary } from '@/composables/supplierPage'

let hosts: Array<{ unmount: () => void }> = []
const withSetup = <T>(fn: () => T): T => {
  let result!: T
  hosts.push(mount(defineComponent({ setup() { result = fn(); return () => h('div') } })))
  return result
}

interface Sent { method: string; url: string; body: unknown }
let sent: Sent[]
let replies: Array<{ method: string; path: string; status: number; body?: unknown }>
let toast: { success: ReturnType<typeof vi.fn>; error: ReturnType<typeof vi.fn> }

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true },
  { id: 2, name: 'Malt House', website_url: 'https://mh.example', country_code: 'CZ', currency: 'CZK', is_active: true },
]
const IMPACT = {
  supplier_id: 1, name: 'Example Homebrew Shop', is_active: true,
  products: 12, price_records: 40, scraper_logs: 3, stock_items: 2,
}
const NO_HISTORY = { ...IMPACT, products: 1, price_records: 0, scraper_logs: 1, stock_items: 0 }

beforeEach(() => {
  sent = []
  replies = []
  localStorage.clear()
  toast = { success: vi.fn(), error: vi.fn() }
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = String(input)
    const method = (init.method || 'GET').toUpperCase()
    sent.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
    const i = replies.findIndex((r) => r.method === method && url.includes(r.path))
    const reply = i >= 0
      ? replies.splice(i, 1)[0]
      : { status: 200, body: url.endsWith('/api/suppliers') ? { suppliers: SUPPLIERS } : {} }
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

const loadPage = async () => {
  const page = withSetup(() => useSuppliersPage())
  await flushPromises()
  sent = []
  return page
}
const calls = () => sent.map((s) => `${s.method} ${s.url.replace('http://localhost:8000', '')}`)

describe('useSuppliersPage: Delete Supplier (#681)', () => {
  it('opening Delete reads what the delete would take, and writes nothing', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/api/suppliers/1/delete-impact', status: 200, body: IMPACT })
    await page.openDeleteDialog(page.suppliers.value[0])
    expect(page.showDeleteDialog.value).toBe(true)
    expect(calls()).toEqual(['GET /api/suppliers/1/delete-impact'])
    expect(page.deleteImpact.value).toEqual(IMPACT)
    expect(page.deleteImpactLoading.value).toBe(false)
  })

  it('a delete confirmed against named price history sends delete_price_history', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/delete-impact', status: 200, body: IMPACT })
    await page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'DELETE', path: '/api/suppliers/1', status: 204 })
    await page.handleDeleteSupplier()
    expect(calls()).toContain('DELETE /api/suppliers/1?delete_price_history=true')
    expect(page.suppliers.value.map((s) => s.name)).toEqual(['Malt House'])
    expect(page.showDeleteDialog.value).toBe(false)
  })

  it('a supplier without price history is deleted without the flag', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/delete-impact', status: 200, body: NO_HISTORY })
    await page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'DELETE', path: '/api/suppliers/1', status: 204 })
    await page.handleDeleteSupplier()
    expect(calls()).toContain('DELETE /api/suppliers/1')
    expect(calls()).not.toContain('DELETE /api/suppliers/1?delete_price_history=true')
  })

  it('when the counts did not load, the delete asks without the flag and says the 409', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/delete-impact', status: 500, body: { detail: 'Internal Server Error' } })
    await page.openDeleteDialog(page.suppliers.value[0])
    expect(page.deleteImpact.value).toBeNull()
    const sentence = 'Example Homebrew Shop has 12 products with 40 price records, which a delete would lose. ' +
      'Deactivate the supplier to keep them, or delete it together with its price history.'
    replies.push({ method: 'DELETE', path: '/api/suppliers/1', status: 409, body: { detail: sentence } })
    await page.handleDeleteSupplier()
    expect(calls()).toContain('DELETE /api/suppliers/1')
    expect(toast.error).toHaveBeenCalledWith(sentence)
    expect(toast.error).not.toHaveBeenCalledWith('Error deleting supplier')
    expect(page.suppliers.value.map((s) => s.name)).toEqual(['Example Homebrew Shop', 'Malt House'])
  })

  it('Deactivate instead keeps the supplier, its products and history, and says so', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/delete-impact', status: 200, body: IMPACT })
    await page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'PUT', path: '/api/suppliers/1', status: 200, body: { ...SUPPLIERS[0], is_active: false } })
    await page.handleDeactivateSupplier()
    const put = sent.find((s) => s.method === 'PUT')!
    expect(put.url).toBe('http://localhost:8000/api/suppliers/1')
    expect(put.body).toEqual({ is_active: false })
    expect(sent.some((s) => s.method === 'DELETE')).toBe(false)
    expect(page.suppliers.value[0].is_active).toBe(false)
    expect(page.showDeleteDialog.value).toBe(false)
    expect(toast.success).toHaveBeenCalledWith(
      'Example Homebrew Shop is deactivated: it is no longer scraped, and its products and price history are kept.')
  })

  it('a refused deactivation is a toast and the dialog stays', async () => {
    const page = await loadPage()
    replies.push({ method: 'GET', path: '/delete-impact', status: 200, body: IMPACT })
    await page.openDeleteDialog(page.suppliers.value[0])
    replies.push({ method: 'PUT', path: '/api/suppliers/1', status: 403, body: { detail: 'Viewers cannot change suppliers' } })
    await page.handleDeactivateSupplier()
    expect(toast.error).toHaveBeenCalledWith('Viewers cannot change suppliers')
    expect(page.showDeleteDialog.value).toBe(true)
  })
})

describe('supplierDeleteSummary', () => {
  it('names products, logs, price records and linked inventory', () => {
    expect(supplierDeleteSummary(IMPACT)).toEqual({
      takes: '12 products and 3 scrape logs',
      priceRecords: '40 price records',
      stockItems: '2 inventory items keep their stock but lose the link to their product.',
      confirmLabel: 'Delete with 40 price records',
      canDeactivate: true,
    })
  })

  it('words single counts and leaves out what is not there', () => {
    expect(supplierDeleteSummary({ ...NO_HISTORY, scraper_logs: 0, is_active: false })).toEqual({
      takes: '1 product and 0 scrape logs',
      priceRecords: null,
      stockItems: null,
      confirmLabel: 'Delete',
      canDeactivate: false,
    })
    expect(supplierDeleteSummary({ ...IMPACT, price_records: 1, stock_items: 1 })).toMatchObject({
      priceRecords: '1 price record',
      stockItems: '1 inventory item keeps its stock but loses the link to its product.',
      confirmLabel: 'Delete with 1 price record',
    })
  })
})

describe('SupplierDeleteDialog (#681)', () => {
  const slot = { template: '<div><slot /></div>' }
  const stubs = {
    Icon: true,
    AlertDialog: slot,
    AlertDialogContent: slot,
    AlertDialogHeader: slot,
    AlertDialogTitle: slot,
    AlertDialogDescription: slot,
    AlertDialogFooter: slot,
    AlertDialogCancel: { template: '<button data-cancel><slot /></button>' },
    AlertDialogAction: { props: ['disabled'], emits: ['click'], template: '<button data-confirm :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
    Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
  }
  const buttonWith = (wrapper: any, text: string) =>
    wrapper.findAll('button').find((b: any) => b.text().trim() === text)

  it('names the price records it would lose and offers Deactivate instead', async () => {
    const wrapper = mount(SupplierDeleteDialog, { props: { open: true, name: 'Example Homebrew Shop', impact: IMPACT }, global: { stubs } })
    const text = wrapper.text().replace(/\s+/g, ' ')
    expect(text).toContain('Example Homebrew Shop')
    expect(text).toContain('12 products and 3 scrape logs')
    expect(text).toContain('40 price records')
    expect(text).toContain('cannot be scraped again')
    expect(text).toContain('2 inventory items keep their stock but lose the link to their product.')
    expect(wrapper.get('[data-confirm]').text()).toBe('Delete with 40 price records')
    await buttonWith(wrapper, 'Deactivate instead').trigger('click')
    expect(wrapper.emitted('deactivate')).toHaveLength(1)
    await wrapper.get('[data-confirm]').trigger('click')
    expect(wrapper.emitted('confirm')).toHaveLength(1)
  })

  it('without price history it is the plain Delete, with no Deactivate', () => {
    const wrapper = mount(SupplierDeleteDialog, { props: { open: true, name: 'Example Homebrew Shop', impact: NO_HISTORY }, global: { stubs } })
    expect(wrapper.get('[data-confirm]').text()).toBe('Delete')
    expect(buttonWith(wrapper, 'Deactivate instead')).toBeUndefined()
    expect(wrapper.text()).not.toContain('price record')
  })

  it('holds Delete while it counts', () => {
    const wrapper = mount(SupplierDeleteDialog, { props: { open: true, name: 'Example Homebrew Shop', impact: null, loading: true }, global: { stubs } })
    expect(wrapper.text()).toContain('Counting what goes with')
    expect(wrapper.get('[data-confirm]').attributes('disabled')).toBeDefined()
  })

  it('an inactive supplier is not offered Deactivate', () => {
    const wrapper = mount(SupplierDeleteDialog, { props: { open: true, name: 'Example Homebrew Shop', impact: { ...IMPACT, is_active: false } }, global: { stubs } })
    expect(buttonWith(wrapper, 'Deactivate instead')).toBeUndefined()
    expect(wrapper.get('[data-confirm]').text()).toBe('Delete with 40 price records')
  })
})
