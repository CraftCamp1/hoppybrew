/**
 * "Goes with" on the product page (#712): a short list of products that go
 * with this one, each with one line saying why, beside a small "Same
 * product at other shops". The name and picture are the links; the price
 * is only text. The real page behind a stubbed `fetch`, and the card alone.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { useCurrency } from '@/composables/useCurrency'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import { useProductGoesWith } from '@/composables/useProductGoesWith'
import type { GoesWithProduct } from '@/composables/useSupplierProducts'
import ProductGoesWithCard from '@/components/products/detail/ProductGoesWithCard.vue'
import ViewPage from '@/pages/products/[id]/index.vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const item = (id: number, overrides: Partial<GoesWithProduct> = {}): GoesWithProduct => ({
  id, name: `Product ${id}`, supplier_id: 2, manufacturer: null, price: '7.00', currency: 'EUR',
  package_size: null, package_unit: null, in_stock: true, image_url: `https://x.test/${id}.jpg`,
  image_local_path: null, taxonomy_subcategory: 'couplers', reason: 'Taps the keg · fits Ball lock',
  source: 'map', ...overrides,
})

const PRODUCT = {
  id: 5, supplier_id: 2, name: 'Keg 19 l', category: 'equipment', currency: 'EUR', price: 90,
  in_stock: true, match_status: 'pending', product_url: 'https://x.test/5', image_url: 'https://x.test/5.jpg',
  description: 'A keg.', package_size: '19 l',
}

let goesWith: unknown
let goesWithStatus = 200
let wrapper: VueWrapper<any> | null = null
let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  localStorage.clear()
  goesWith = [item(7), item(8, { name: 'CO2 regulator', reason: 'Sets the CO2 pressure', in_stock: false })]
  goesWithStatus = 200
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn() }))
  vi.stubGlobal('useRoute', () => ({ path: '/products/5', query: {}, params: { id: '5' } }))
  fetchMock = vi.fn(async (input: unknown) => {
    const url = new URL(String(input))
    let status = 200
    let body: unknown = []
    if (url.pathname === '/api/suppliers') body = { suppliers: [{ id: 2, name: 'Example Homebrew Shop', country_code: 'SK' }] }
    else if (url.pathname === '/api/supplier-products/5') body = PRODUCT
    else if (url.pathname === '/api/supplier-products/5/goes-with') {
      status = goesWithStatus
      body = status < 400 ? goesWith : { detail: 'Product not found' }
    }
    const text = JSON.stringify(body)
    return {
      ok: status < 400, status, statusText: '',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => body, text: async () => text, clone() { return this },
    }
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const STUBS = {
  Icon,
  NuxtLink,
  Alert: { template: '<div class="alert"><slot /></div>' },
  AlertTitle: { template: '<div><slot /></div>' },
  AlertDescription: { template: '<div class="alert-description"><slot /></div>' },
}

describe('ProductGoesWithCard', () => {
  const mountCard = (props: Partial<InstanceType<typeof ProductGoesWithCard>['$props']> = {}) =>
    mount(ProductGoesWithCard, {
      props: { items: [item(7)], loading: false, error: null, supplierName: () => 'Example Homebrew Shop', ...props },
      global: { stubs: STUBS },
    })

  it('lists each with its reason; the name and picture open it, the price does not', () => {
    const card = mountCard({ items: [item(7), item(8, { in_stock: false })] })
    const rows = card.findAll('li')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('Taps the keg · fits Ball lock')
    expect(rows[0].findAll('a').map((a) => a.attributes('href'))).toEqual(['/products/7', '/products/7'])
    const price = rows[0].findAll('p').find((p) => p.text().includes('7.00'))!
    expect(price.element.closest('a')).toBeNull()
    expect(rows[0].text()).toContain('Example Homebrew Shop')
    expect(rows[1].text()).toContain('Out of stock')
  })

  it('is not shown when there is nothing to suggest', () => {
    expect(mountCard({ items: [] }).find('[data-testid="goes-with"]').exists()).toBe(false)
    expect(mountCard({ items: [], loading: true }).text()).toContain('Finding what goes with it…')
    expect(mountCard({ items: [], error: 'Failed to load suggestions' }).text()).toContain('Failed to load suggestions')
  })
})

describe('useProductGoesWith', () => {
  it('loads the list, and says when it cannot', async () => {
    const g = useProductGoesWith()
    await g.load(5)
    expect(g.items.value.map((i) => i.id)).toEqual([7, 8])
    expect(g.error.value).toBeNull()

    goesWithStatus = 404
    await g.load(5)
    expect(g.items.value).toEqual([])
    expect(g.error.value).toBeTruthy()
    expect(g.loading.value).toBe(false)
  })
})

describe('the product page (#712)', () => {
  it('shows what goes with the product beside the same product elsewhere', async () => {
    wrapper = mount(ViewPage as never, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
    await flushPromises()
    const asked = fetchMock.mock.calls.map(([input]) => new URL(String(input)).pathname)
    expect(asked).toContain('/api/supplier-products/5/goes-with')
    const card = wrapper.get('[data-testid="goes-with"]')
    expect(card.text()).toContain('Goes with')
    expect(card.text()).toContain('CO2 regulator')
    expect(card.text()).toContain('Sets the CO2 pressure')
    expect(wrapper.get('[data-testid="same-product-elsewhere"]').text()).toContain('Same product at other shops')
    // Side by side from md while there are suggestions.
    expect(card.element.parentElement!.classList).toContain('md:grid-cols-2')
  })

  it('gives the other shops the whole width when nothing goes with it', async () => {
    goesWith = []
    wrapper = mount(ViewPage as never, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
    await flushPromises()
    expect(wrapper.find('[data-testid="goes-with"]').exists()).toBe(false)
    const elsewhere = wrapper.get('[data-testid="same-product-elsewhere"]')
    expect(elsewhere.element.parentElement!.classList).not.toContain('md:grid-cols-2')
  })
})
