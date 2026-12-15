/**
 * The product view's components (#66), split out of
 * pages/products/[id]/index.vue: header, main card, inventory, information
 * with the alias editor, supplier, other listings, price history, timestamps
 * and the Add to Shopping List dialog. What each shows from its props, and
 * which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProductAddToListDialog from '@/components/products/detail/ProductAddToListDialog.vue'
import ProductComparisonsCard from '@/components/products/detail/ProductComparisonsCard.vue'
import ProductDetailHeader from '@/components/products/detail/ProductDetailHeader.vue'
import ProductInfoCard from '@/components/products/detail/ProductInfoCard.vue'
import ProductInventoryCard from '@/components/products/detail/ProductInventoryCard.vue'
import ProductPriceHistoryCard from '@/components/products/detail/ProductPriceHistoryCard.vue'
import ProductSummaryCard from '@/components/products/detail/ProductSummaryCard.vue'
import ProductSupplierCard from '@/components/products/detail/ProductSupplierCard.vue'
import ProductTimestampsCard from '@/components/products/detail/ProductTimestampsCard.vue'
import { formatProductDate } from '@/composables/productDetail'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: { props: ['name'], template: '<i :data-icon="name" />' },
  NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Dialog: slot,
  DialogContent: slot,
  DialogHeader: slot,
  DialogTitle: slot,
  DialogDescription: slot,
  DialogFooter: slot,
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}
const PRODUCT = {
  id: 1, supplier_id: 1, name: 'Pilsner Malt', manufacturer: 'Weyermann', category: 'malt', price: 38.9,
  currency: 'EUR', package_size: '25 kg', package_unit: 'kg', package_size_value: 25, price_per_unit: 1.556,
  in_stock: true, stock_quantity: 0, ebc_color: '3-4.5', external_product_id: 'MAR-1', match_status: 'matched',
  product_url: 'https://shop.example.com/p/pils', first_seen_at: '2026-10-02T09:30:00Z', created_at: '2026-10-02T09:30:00Z',
} as any
const buttonWith = (wrapper: any, text: string) =>
  wrapper.findAll('button').find((b: any) => b.text().trim() === text)

describe('ProductDetailHeader', () => {
  it('sends Back, Add to List, Refresh details, Edit and Delete', async () => {
    const wrapper = mount(ProductDetailHeader, { props: { ready: true }, global: { stubs } })
    const buttons = wrapper.findAll('button')
    for (const b of buttons) await b.trigger('click')
    expect(Object.keys(wrapper.emitted())).toEqual(expect.arrayContaining(['back', 'add-to-list', 'refresh-details', 'edit', 'delete']))
    expect(buttons.map((b) => b.text().trim())).toEqual(['', 'Add to List', 'Refresh details', 'Edit', 'Delete'])
  })

  // Refresh details is the only way the page sends the refresh (#681).
  it('holds Refresh details until the product has loaded and while it runs', () => {
    const refresh = (props: Record<string, unknown>) =>
      mount(ProductDetailHeader, { props: props as never, global: { stubs } })
        .findAll('button').find((b) => b.text().includes('Refresh details'))!
    expect(refresh({ ready: false }).attributes('disabled')).toBeDefined()
    expect(refresh({ ready: true, refreshing: true }).attributes('disabled')).toBeDefined()
    expect(refresh({ ready: true }).attributes('disabled')).toBeUndefined()
  })
})

describe('ProductSummaryCard', () => {
  it('shows the image, the price with its change and stock', () => {
    const wrapper = mount(ProductSummaryCard, {
      props: { product: { ...PRODUCT, image_url: '/p.png' }, priceChange: { amount: 2.4, percentage: '6.6', isIncrease: true } },
      global: { stubs },
    })
    expect(wrapper.get('img').attributes('src')).toBe('/p.png')
    expect(wrapper.text()).toContain('€38.90')
    expect(wrapper.text()).toContain('+6.6%')
    expect(wrapper.text()).toContain('In Stock')
    expect(wrapper.text()).toContain('Matched')
  })

  it('shows the category icon without an image, and a fall without a +', () => {
    const wrapper = mount(ProductSummaryCard, {
      props: { product: { ...PRODUCT, in_stock: false, category: 'hop' }, priceChange: { amount: -1, percentage: '-10.0', isIncrease: false } },
      global: { stubs },
    })
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('[data-icon="lucide:hop"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('-10.0%')
    expect(wrapper.text()).toContain('Out of Stock')
  })
})

describe('ProductInventoryCard', () => {
  const mountCard = (props: Record<string, unknown>) =>
    mount(ProductInventoryCard, { props: { items: [], loading: false, error: null, summary: null, ...props } as any, global: { stubs } })

  it('shows loading, an error, or nothing linked yet', () => {
    expect(mountCard({ loading: true }).text()).toContain('Loading inventory...')
    expect(mountCard({ error: 'Failed to load inventory' }).text()).toContain('Failed to load inventory')
    expect(mountCard({}).text()).toContain('No inventory entries for this product yet.')
  })

  it('lists the linked items with the total and the nearest expiry', () => {
    const wrapper = mountCard({
      items: [{ id: 4, name: 'Sack A', category: 'fermentable', current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-03-15' }],
      summary: { totalStock: 25000, unit: 'g', nearestExpiry: '2027-03-15' },
    })
    expect(wrapper.text()).toContain('On hand: 25000 g')
    expect(wrapper.text()).toContain('Nearest expiry: 15 Mar 2027')
    expect(wrapper.get('a').attributes('href')).toBe('/inventory/items/4')
  })
})

describe('ProductInfoCard', () => {
  it('shows the specs and edits the aliases', async () => {
    const wrapper = mount(ProductInfoCard, {
      props: { product: PRODUCT, aliases: ['Pils', 'Pilsen Malt'], savingAliases: true, newAlias: '' },
      global: { stubs },
    })
    const text = wrapper.text()
    expect(text).toContain('25 kg')
    expect(text).toContain('€1.56/kg')
    expect(text).toContain('3-4.5')
    expect(text).toContain('Stock Quantity')
    expect(text).toContain('MAR-1')
    expect(text).toContain('Saving…')
    await wrapper.findAll('button[aria-label="Remove alias"]')[1].trigger('click')
    expect(wrapper.emitted('remove-alias')).toEqual([['Pilsen Malt']])
    const input = wrapper.get('input')
    await input.setValue('Bohemian')
    expect(wrapper.emitted('update:newAlias')).toEqual([['Bohemian']])
    await input.trigger('keydown', { key: 'Enter' })
    await input.trigger('blur')
    expect(wrapper.emitted('add-alias')).toHaveLength(2)
  })
})

describe('ProductSupplierCard', () => {
  it('shows the supplier, or Unknown and N/A without one', () => {
    const wrapper = mount(ProductSupplierCard, {
      props: { product: PRODUCT, supplier: { id: 1, name: 'Example Homebrew Shop', country_code: 'SK', currency: 'EUR', website_url: 'https://shop.example.com', is_active: true } as any },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('🇸🇰')
    expect(wrapper.text()).toContain('Example Homebrew Shop')
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual(['https://shop.example.com', 'https://shop.example.com/p/pils'])
    const none = mount(ProductSupplierCard, { props: { product: { ...PRODUCT, product_url: '' }, supplier: undefined }, global: { stubs } })
    expect(none.text()).toContain('Unknown')
    expect(none.findAll('a')).toHaveLength(0)
  })
})

describe('ProductComparisonsCard', () => {
  it('lists the matches with supplier and reasons in one line', () => {
    const wrapper = mount(ProductComparisonsCard, {
      props: {
        loading: false,
        error: null,
        matches: [{ product: { id: 2, name: 'Pilsner Malt Weyermann', supplier_id: 2, price: 41.5, currency: 'EUR', match_score: 46.7, match_reasons: [] }, score: 47, reasons: ['Similar name'] }],
        supplierName: (id?: number) => (id === 2 ? 'Other Example Shop' : 'Unknown'),
      },
      global: { stubs },
    })
    expect(wrapper.get('a').attributes('href')).toBe('/products/2')
    expect(wrapper.text()).toContain('Other Example Shop')
    // The score is the line's tooltip, not a badge (#712).
    expect(wrapper.text()).not.toContain('Score')
    expect(wrapper.get('li').attributes('title')).toBe('Match score 47')
    expect(wrapper.text()).toContain('Similar name')
    expect(wrapper.text()).toContain('€41.50')
    expect(wrapper.text()).toContain('—')
  })

  it('shows loading, an error, or no matches', () => {
    const mountCard = (props: Record<string, unknown>) =>
      mount(ProductComparisonsCard, { props: { loading: false, error: null, matches: [], supplierName: () => '', ...props } as any, global: { stubs } })
    expect(mountCard({ loading: true }).text()).toContain('Loading similar products…')
    expect(mountCard({ error: 'Failed to load comparison products' }).text()).toContain('Failed to load comparison products')
    expect(mountCard({}).text()).toContain('No obvious cross-supplier matches found yet.')
  })
})

describe('ProductPriceHistoryCard and ProductTimestampsCard', () => {
  it('lists each price with the change from the one before', () => {
    const wrapper = mount(ProductPriceHistoryCard, {
      props: { priceHistory: [
        { price: 38.9, currency: 'EUR', recorded_at: '2026-11-29T09:30:00Z' },
        { price: 36.5, currency: 'EUR', recorded_at: '2026-11-11T09:30:00Z' },
      ] },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('+2.40 EUR')
    expect(wrapper.text()).toContain('38.90 EUR')
    expect(wrapper.text()).toContain(formatProductDate('2026-11-29T09:30:00Z'))
    expect(mount(ProductPriceHistoryCard, { props: { priceHistory: [] }, global: { stubs } }).text()).toContain('No price history available yet')
  })

  it('writes the four timestamps, N/A when missing', () => {
    const text = mount(ProductTimestampsCard, { props: { product: PRODUCT }, global: { stubs } }).text()
    expect(text).toContain(formatProductDate('2026-10-02T09:30:00Z'))
    expect(text).toContain('N/A')
  })
})

describe('ProductAddToListDialog', () => {
  it('edits quantity and reason by v-model and adds', async () => {
    const wrapper = mount(ProductAddToListDialog, {
      props: { open: true, quantity: 1, priority: 'normal', reason: '', productName: 'Pilsner Malt', adding: false },
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Add Pilsner Malt to your shopping list')
    await wrapper.get('input[type="number"]').setValue('3')
    expect(wrapper.emitted('update:quantity')).toEqual([[3]])
    await wrapper.get('textarea').setValue('Next pils')
    expect(wrapper.emitted('update:reason')).toEqual([['Next pils']])
    expect(wrapper.findAll('.option').map((o) => o.attributes('data-value'))).toEqual(['low', 'normal', 'high', 'urgent'])
    await buttonWith(wrapper, 'Add to List').trigger('click')
    expect(wrapper.emitted('add')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel').trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('is disabled while adding', () => {
    const wrapper = mount(ProductAddToListDialog, {
      props: { open: true, quantity: 1, priority: 'normal', reason: '', adding: true },
      global: { stubs },
    })
    expect(buttonWith(wrapper, 'Add to List').attributes('disabled')).toBeDefined()
  })
})
