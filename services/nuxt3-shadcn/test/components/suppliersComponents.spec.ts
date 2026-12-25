/**
 * The Supplier Management page's components (#66), split out of
 * pages/suppliers.vue: the stat tiles, the table and the cards, and the
 * dialogs. What each shows from its props, and which events it sends.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'

import SupplierAddDialog from '@/components/suppliers/SupplierAddDialog.vue'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import SupplierDeleteDialog from '@/components/suppliers/SupplierDeleteDialog.vue'
import SupplierEditDialog from '@/components/suppliers/SupplierEditDialog.vue'
import SupplierImportDialog from '@/components/suppliers/SupplierImportDialog.vue'
import SupplierScraperConfigDialog from '@/components/suppliers/SupplierScraperConfigDialog.vue'
import SupplierStatsCards from '@/components/suppliers/SupplierStatsCards.vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import { emptySupplierForm, defaultScraperConfig } from '@/composables/supplierPage'
import { countryOptions } from '@/lib/countries'

const SUPPLIERS = [
  { id: 1, name: 'Example Homebrew Shop', website_url: 'https://shop.example.com', country_code: 'SK', currency: 'EUR', is_active: true, last_scraped_at: '2026-11-28T09:30:00Z' },
  { id: 2, name: 'Second Example Shop', website_url: 'https://second-shop.example.com', country_code: 'CZ', currency: 'CZK', is_active: false },
] as any[]

const slot = { template: '<div><slot /></div>' }
// The menus and dialogs render in place, so their items can be found and clicked.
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
  AlertDialog: slot,
  AlertDialogContent: slot,
  AlertDialogHeader: slot,
  AlertDialogTitle: slot,
  AlertDialogDescription: slot,
  AlertDialogFooter: slot,
  AlertDialogCancel: { template: '<button data-cancel><slot /></button>' },
  AlertDialogAction: { emits: ['click'], template: '<button data-confirm @click="$emit(\'click\')"><slot /></button>' },
  Select: slot,
  SelectTrigger: slot,
  SelectValue: true,
  SelectContent: slot,
  SelectItem: { props: ['value'], template: '<div class="option" :data-value="value"><slot /></div>' },
}
const buttonWith = (wrapper: any, text: string) =>
  wrapper.findAll('button').find((b: any) => b.text().trim() === text)

describe('SupplierStatsCards', () => {
  it('shows the counts, and a dash for totals not loaded yet', () => {
    const wrapper = mount(SupplierStatsCards, {
      props: { stats: { totalSuppliers: 3, activeSuppliers: 2, totalProducts: null, pendingReview: 1249 } },
      global: { stubs },
    })
    expect(wrapper.findAll('[data-testid="list-stat-value"]').map((s) => s.text())).toEqual(['3', '2', '--', (1249).toLocaleString()])
  })
})

describe.each([
  ['SupplierTable', SupplierTable],
  ['SupplierCardGrid', SupplierCardGrid],
])('%s', (_name, component) => {
  const mountList = (suppliers = SUPPLIERS, scraping = false) =>
    mount(component as any, { props: { suppliers, scraping }, global: { stubs } })

  // Release phase 4 (M1): the site address is text from a person or an
  // import, so only a web address becomes a link.
  it('links the site address, and never a script address', () => {
    const wrapper = mountList([
      { ...SUPPLIERS[0] },
      { ...SUPPLIERS[1], id: 3, name: 'Planted', website_url: 'javascript:alert(document.cookie)' },
    ] as any[])
    const site = wrapper.findAll('a').find((a) => a.text() === 'https://shop.example.com')
    expect(site?.attributes('href')).toBe('https://shop.example.com')
    expect(site?.attributes('rel')).toContain('noopener')
    const planted = wrapper.findAll('a').find((a) => a.text().includes('javascript:'))
    expect(planted?.attributes('href')).toBeUndefined()
    expect(wrapper.html()).not.toContain('href="javascript:')
  })

  it('lists each supplier with its flag, status, last scrape and products link', () => {
    const text = mountList().text()
    expect(text).toContain('Example Homebrew Shop')
    expect(text).toContain('🇸🇰')
    expect(text).toContain('Inactive')
    expect(text).toContain('28 Nov 2026, 09:30')
    expect(text).toContain('Never')
    expect(mountList().find('a[href="/products?supplier=1"]').exists()).toBe(true)
  })

  it('sends each row action with its supplier', async () => {
    const wrapper = mountList([SUPPLIERS[0]])
    const items = wrapper.findAll('button.menu-item')
    expect(items.map((b) => b.text().trim())).toEqual(['Scraped Products', 'Edit', 'Configure Scraper', 'Import CSV', 'Full Scrape', 'Delete'])
    for (const item of items) await item.trigger('click')
    expect(wrapper.emitted('edit')).toEqual([[SUPPLIERS[0]]])
    expect(wrapper.emitted('configure')).toEqual([[SUPPLIERS[0]]])
    expect(wrapper.emitted('import')).toEqual([[SUPPLIERS[0]]])
    expect(wrapper.emitted('delete')).toEqual([[SUPPLIERS[0]]])
    expect(wrapper.emitted('scrape')).toEqual([[SUPPLIERS[0], true]])
    expect(wrapper.emitted('products')).toEqual([[SUPPLIERS[0]]])
  })

  it('starts a quick scrape, disabled while one runs', async () => {
    const wrapper = mountList([SUPPLIERS[0]])
    const scrape = wrapper.findAll('button').find((b) => b.text().trim() === 'Scrape' || b.attributes('title') === 'Scrape')!
    await scrape.trigger('click')
    expect(wrapper.emitted('scrape')).toEqual([[SUPPLIERS[0], false]])
    const busy = mountList([SUPPLIERS[0]], true)
    const busyScrape = busy.findAll('button').find((b) => b.text().trim() === 'Scrape' || b.attributes('title') === 'Scrape')!
    expect(busyScrape.attributes('disabled')).toBeDefined()
  })

  it('says how to start when there are no suppliers', () => {
    expect(mountList([]).text()).toContain('No suppliers configured yet. Click "Add Supplier" to get started.')
  })
})

describe('the supplier dialogs', () => {
  it('Add writes into the form and saves only with a name and a website', async () => {
    const form = reactive(emptySupplierForm())
    const wrapper = mount(SupplierAddDialog, {
      props: { open: true, form, currencyOptions: [{ value: 'EUR', label: '€ EUR' }] },
      global: { stubs },
    })
    expect(buttonWith(wrapper, 'Add Supplier').attributes('disabled')).toBeDefined()
    await wrapper.get('#name').setValue('Other Example Shop')
    await wrapper.get('#website').setValue('https://other-shop.example.com')
    expect(form).toMatchObject({ name: 'Other Example Shop', website_url: 'https://other-shop.example.com' })
    expect(wrapper.findAll('.option').map((o) => o.attributes('data-value'))).toEqual([...countryOptions().map(({ value }) => value), 'EUR'])
    await buttonWith(wrapper, 'Add Supplier').trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    await buttonWith(wrapper, 'Cancel').trigger('click')
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('Edit writes into the selected supplier and saves', async () => {
    const supplier = { ...SUPPLIERS[0] }
    const wrapper = mount(SupplierEditDialog, {
      props: { open: true, supplier, currencyOptions: [] },
      global: { stubs },
    })
    await wrapper.get('#edit-notes').setValue('Malt and hops')
    expect(supplier.notes).toBe('Malt and hops')
    await buttonWith(wrapper, 'Save Changes').trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    expect(mount(SupplierEditDialog, { props: { open: true, supplier: null, currencyOptions: [] }, global: { stubs } }).find('#edit-name').exists()).toBe(false)
  })

  it('Delete names the supplier and confirms', async () => {
    const wrapper = mount(SupplierDeleteDialog, { props: { open: true, name: 'Example Homebrew Shop' }, global: { stubs } })
    expect(wrapper.get('strong').text()).toBe('Example Homebrew Shop')
    await wrapper.get('[data-confirm]').trigger('click')
    expect(wrapper.emitted('confirm')).toHaveLength(1)
  })

  it('Configure Scraper shows the selectors for the generic scraper only', async () => {
    // The type list comes from the server (scraperConfigTypes.spec.ts).
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
    const config = reactive(defaultScraperConfig(''))
    const mountConfig = (configExists: boolean, loading = false) =>
      mount(SupplierScraperConfigDialog, {
        props: { open: true, config, configExists, supplierName: 'Example Homebrew Shop', loading },
        global: { stubs },
      })
    const wrapper = mountConfig(false)
    expect(wrapper.text()).toContain('Set up web scraping configuration for Example Homebrew Shop')
    expect(wrapper.find('#sel-card').exists()).toBe(true)
    expect(buttonWith(wrapper, 'Create Configuration').attributes('disabled')).toBeDefined()
    await wrapper.get('#base-url').setValue('https://shop.example.com/shop')
    expect(config.base_url).toBe('https://shop.example.com/shop')
    await buttonWith(wrapper, 'Create Configuration').trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
    config.scraper_type = 'sitemap_shop'
    const existing = mountConfig(true)
    expect(existing.find('#sel-card').exists()).toBe(false)
    expect(buttonWith(existing, 'Update Configuration')).toBeDefined()
    expect(buttonWith(mountConfig(true, true), 'Update Configuration').attributes('disabled')).toBeDefined()
  })

  it('Import passes the picked file on and shows the refusal or the result', async () => {
    const wrapper = mount(SupplierImportDialog, {
      props: { open: true, supplierName: 'Example Homebrew Shop', importing: false, importError: 'File too large. The maximum size is 5 MB.', importResult: null },
      global: { stubs },
    })
    expect(wrapper.get('[data-testid="csv-import-error"]').text()).toContain('File too large. The maximum size is 5 MB.')
    expect(buttonWith(wrapper, 'Cancel')).toBeDefined()
    await wrapper.get('input[type="file"]').trigger('change')
    expect(wrapper.emitted('file-change')).toHaveLength(1)

    const errors = ['e1', 'e2', 'e3', 'e4', 'e5', 'e6', 'e7']
    const done = mount(SupplierImportDialog, {
      props: { open: true, importing: false, importError: null, importResult: { imported: 2, updated: 1, errors } },
      global: { stubs },
    })
    expect(done.text()).toContain('Import completed!')
    expect(done.text()).toContain('7 errors:')
    expect(done.findAll('li').map((li) => li.text())).toEqual(['e1', 'e2', 'e3', 'e4', 'e5', '... and 2 more'])
    expect(buttonWith(done, 'Done')).toBeDefined()
    const busy = mount(SupplierImportDialog, {
      props: { open: true, importing: true, importError: null, importResult: null },
      global: { stubs },
    })
    expect(buttonWith(busy, 'Importing...').attributes('disabled')).toBeDefined()
  })
})
