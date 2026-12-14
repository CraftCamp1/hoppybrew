/**
 * #767: a viewer was offered the edit and delete buttons on the Products page
 * (and Import, Match All, Load Images, Add Product), all writes the API
 * refuses. A viewer now gets the catalogue without them; a brewer still has
 * them. Export only reads, so a viewer keeps it.
 *
 * The real page with the real composables, behind a stubbed `fetch` that
 * answers `/auth/me` with the role under test.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { clearCurrentUser } from '@/composables/useCurrentUser'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useViewMode } from '@/composables/useViewMode'
import ProductsPage from '@/pages/products/index.vue'
import ProductTable from '@/components/products/ProductTable.vue'
import ProductGrid from '@/components/products/ProductGrid.vue'
import ProductBulkActionsBar from '@/components/products/ProductBulkActionsBar.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const PRODUCTS = [
  { id: 5, supplier_id: 2, name: 'Test Pale Malt', category: 'fermentable', currency: 'EUR', price: 18, in_stock: true, match_status: 'matched', product_url: 'https://shop.test/5' },
]

let wrapper: VueWrapper<any> | null = null
let role: string

const STUBS = {
  Icon,
  NuxtLink,
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
}

beforeEach(() => {
  localStorage.clear()
  clearCurrentUser()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useViewMode', useViewMode)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: undefined }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('useRoute', () => ({ path: '/products', query: {}, params: {} }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown) => {
    const url = new URL(String(input))
    let body: unknown = {}
    if (url.pathname.endsWith('/auth/me')) {
      body = { id: 1, username: 'test-user', email: 'user@example.test', full_name: 'Test User', role, is_active: true, is_verified: true, created_at: '2026-01-01T00:00:00Z' }
    } else if (url.pathname === '/api/supplier-products') {
      body = { products: PRODUCTS, total: PRODUCTS.length }
    } else if (url.pathname === '/api/suppliers') {
      body = { suppliers: [{ id: 2, name: 'Test Malt Shop', country_code: 'CZ' }] }
    }
    return { ok: true, status: 200, statusText: '', json: async () => body }
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  clearCurrentUser()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const mountAs = async (who: string, view: 'table' | 'grid' = 'table') => {
  role = who
  localStorage.setItem('viewMode:products', view)
  useViewMode('products', 'table', ['grid', 'table', 'grouped']).value = view
  wrapper = mount(ProductsPage, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
  await flushPromises()
  return wrapper
}

const labels = (w: VueWrapper<any>) =>
  w.findAll('button').map((b) => (b.attributes('aria-label') || b.text()).trim())

describe('Products for a viewer (#767)', () => {
  it('offers a viewer no edit or delete button in the table, and no Actions column', async () => {
    const page = await mountAs('viewer')
    const table = page.findComponent(ProductTable)
    expect(table.exists()).toBe(true)
    expect(table.text()).toContain('Test Pale Malt')
    expect(table.find('[aria-label="Edit Test Pale Malt"]').exists()).toBe(false)
    expect(table.find('[aria-label="Delete Test Pale Malt"]').exists()).toBe(false)
    expect(table.text()).not.toContain('Actions')
  })

  it('offers a viewer no edit or delete button on a grid card', async () => {
    const page = await mountAs('viewer', 'grid')
    const grid = page.findComponent(ProductGrid)
    expect(grid.exists()).toBe(true)
    expect(grid.find('[aria-label="Edit Test Pale Malt"]').exists()).toBe(false)
    expect(grid.find('[aria-label="Delete Test Pale Malt"]').exists()).toBe(false)
  })

  it('leaves a viewer Export but none of the header writes', async () => {
    const page = await mountAs('viewer')
    const shown = labels(page).join(' | ')
    expect(shown).toContain('Export CSV')
    for (const write of ['Import CSV', 'Match All', 'Load Images', 'Add Product']) {
      expect(shown).not.toContain(write)
    }
  })

  it('shows a viewer only Export in the selection bar', async () => {
    const page = await mountAs('viewer')
    page.findComponent(ProductTable).vm.$emit('toggle-select', 5)
    await flushPromises()
    const bar = page.findComponent(ProductBulkActionsBar)
    expect(bar.text()).toContain('Export Selected')
    expect(bar.text()).not.toContain('Delete Selected')
    expect(bar.text()).not.toContain('Add to Shopping List')
  })

  it('still offers a brewer every button', async () => {
    const page = await mountAs('brewer')
    const table = page.findComponent(ProductTable)
    expect(table.find('[aria-label="Edit Test Pale Malt"]').exists()).toBe(true)
    expect(table.find('[aria-label="Delete Test Pale Malt"]').exists()).toBe(true)
    const shown = labels(page).join(' | ')
    for (const action of ['Import CSV', 'Export CSV', 'Match All', 'Load Images', 'Add Product']) {
      expect(shown).toContain(action)
    }
  })
})
