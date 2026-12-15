/**
 * Product view and Supplier Management follow-ups (#591), component side:
 *
 *  5. The product view's Add to List and Delete wait for the product.
 *  8. The supplier table and cards open the supplier's Products dialog, and
 *     the page wires it; the dialog says when the products could not be
 *     read.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ProductDetailHeader from '@/components/products/detail/ProductDetailHeader.vue'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import SupplierProductsDialog from '@/components/suppliers/SupplierProductsDialog.vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import SuppliersPage from '@/pages/suppliers/index.vue'
import type { ScraperLog, SupplierProduct } from '@/composables/useSupplierScraper'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true,
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Switch: true,
  DropdownMenu: slot,
  DropdownMenuTrigger: slot,
  DropdownMenuContent: slot,
  DropdownMenuItem: { emits: ['click'], template: '<button class="menu-item" @click="$emit(\'click\')"><slot /></button>' },
  DropdownMenuSeparator: true,
  Dialog: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Alert: slot,
  AlertTitle: slot,
  AlertDescription: slot,
}

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true },
]

describe('ProductDetailHeader (#591 item 5)', () => {
  const buttonsOf = (ready: boolean) =>
    Object.fromEntries(
      mount(ProductDetailHeader, { props: { ready }, global: { stubs } })
        .findAll('button')
        .map((b) => [b.text().trim(), b])
    )

  it('keeps Add to List and Delete disabled until the product has loaded', async () => {
    const loading = buttonsOf(false)
    expect(loading.Delete.attributes('disabled')).toBeDefined()
    expect(loading['Add to List'].attributes('disabled')).toBeDefined()
    expect(loading[''].attributes('disabled')).toBeUndefined() // Back
  })

  it('enables them once it has', () => {
    const ready = buttonsOf(true)
    expect(ready.Delete.attributes('disabled')).toBeUndefined()
    expect(ready['Add to List'].attributes('disabled')).toBeUndefined()
  })
})

describe.each([
  ['SupplierTable', SupplierTable],
  ['SupplierCardGrid', SupplierCardGrid],
])('%s opens the Products dialog (#591 item 8)', (_name, component) => {
  it('sends "products" with the supplier from the row menu', async () => {
    const wrapper = mount(component as any, { props: { suppliers: SUPPLIERS, scraping: false }, global: { stubs } })
    const item = wrapper.findAll('button.menu-item').find((b) => b.text().trim() === 'Scraped Products')
    expect(item, 'a "Scraped Products" menu item').toBeTruthy()
    await item!.trigger('click')
    expect(wrapper.emitted('products')).toEqual([[SUPPLIERS[0]]])
  })
})

describe('SupplierProductsDialog', () => {
  const base = { open: true, supplier: SUPPLIERS[0], products: [] as SupplierProduct[], scraperLogs: [] as ScraperLog[], scraping: false, matching: false }

  it('says why when the products could not be read, instead of "no products scraped yet"', () => {
    const text = mount(SupplierProductsDialog, { props: { ...base, error: 'Internal Server Error' }, global: { stubs } }).text()
    expect(text).toContain('Could not load the products')
    expect(text).toContain('Internal Server Error')
    expect(text).not.toContain('No products scraped yet')
  })

  it('still says there are none when there are none', () => {
    const text = mount(SupplierProductsDialog, { props: { ...base, error: null }, global: { stubs } }).text()
    expect(text).toContain('No products scraped yet')
  })
})

describe('the Supplier Management page', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.stubGlobal('definePageMeta', () => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: unknown) => {
      const url = String(input)
      const body = url.endsWith('/api/suppliers')
        ? { suppliers: SUPPLIERS }
        : url.includes('/api/suppliers/1/products')
          ? [{ id: 5, supplier_id: 1, name: 'Pilsner Malt', product_url: '', match_status: 'matched' }]
          : url.includes('limit=1')
            ? { total: 1, products: [] as unknown[] }
            : []
      return {
        ok: true,
        status: 200,
        statusText: '',
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => body,
        text: async () => JSON.stringify(body),
        clone() { return this },
      }
    }))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('opens the supplier’s Products dialog from the table', async () => {
    const page = mount(SuppliersPage, {
      global: { stubs: { ...stubs, Button: { template: '<button><slot /></button>' }, SupplierAddDialog: true, SupplierEditDialog: true, SupplierDeleteDialog: true, SupplierScraperConfigDialog: true, SupplierImportDialog: true, SupplierStatsCards: true } },
    })
    await flushPromises()
    const dialog = () => page.findComponent(SupplierProductsDialog)
    expect(dialog().props('open')).toBe(false)
    page.findComponent(SupplierTable).vm.$emit('products', SUPPLIERS[0])
    await flushPromises()
    expect(dialog().props('open')).toBe(true)
    expect(dialog().props('supplier')).toMatchObject({ id: 1 })
    expect(dialog().text()).toContain('Pilsner Malt')
    page.unmount()
  })
})
