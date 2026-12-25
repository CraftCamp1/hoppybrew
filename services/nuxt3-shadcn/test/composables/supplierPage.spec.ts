/**
 * The Supplier Management page's pure helpers (#66), split out of
 * pages/suppliers.vue: the empty form, the default scraper configuration,
 * the options and the formatters.
 */
import { describe, expect, it } from 'vitest'
import { setLanguage } from '@/lib/translate'

import {
  defaultScraperConfig,
  emptySupplierForm,
  formatSupplierDate,
  formatSupplierStat,
  scraperLogStatusClass,
  supplierCurrencyOptions,
} from '@/composables/supplierPage'
import { SUPPORTED_CURRENCIES } from '@/composables/useCurrency'

describe('emptySupplierForm', () => {
  it('starts in Slovakia, in EUR, active and blank', () => {
    expect(emptySupplierForm()).toEqual({
      name: '',
      website_url: '',
      country_code: 'SK',
      currency: 'EUR',
      contact_email: '',
      contact_phone: '',
      notes: '',
      is_active: true,
    })
  })

  it('starts in the country of the brewer', () => {
    expect(emptySupplierForm('CZ').country_code).toBe('CZ')
  })

  it('hands out a new object each time', () => {
    const a = emptySupplierForm()
    a.name = 'Example Homebrew Shop'
    expect(emptySupplierForm().name).toBe('')
  })
})

describe('defaultScraperConfig', () => {
  it('is the generic scraper on the given URL', () => {
    const config = defaultScraperConfig('https://shop.example')
    expect(config).toMatchObject({
      scraper_type: 'generic',
      base_url: 'https://shop.example',
      pagination_config: { type: 'numbered_pages', max_pages: 10 },
      rate_limit_seconds: 3,
      is_active: true,
    })
    expect(config.selectors).toEqual({
      product_card: '.product-item',
      product_name: 'h2, .product-name, .title',
      price: '.price, .product-price',
      product_url: 'a',
      image: 'img',
      specs: {},
    })
  })

  it('does not share its selectors between calls', () => {
    const a = defaultScraperConfig('')
    a.selectors!.price = '.cena'
    expect(defaultScraperConfig('').selectors!.price).toBe('.price, .product-price')
  })
})

describe('options', () => {
  it('labels each currency with its symbol', () => {
    expect(supplierCurrencyOptions([{ code: 'EUR', symbol: '€' }, { code: 'CZK', symbol: 'Kč' }])).toEqual([
      { value: 'EUR', label: '€ EUR' },
      { value: 'CZK', label: 'Kč CZK' },
    ])
    expect(supplierCurrencyOptions(SUPPORTED_CURRENCIES)[0].value).toBe(SUPPORTED_CURRENCIES[0].code)
  })
})

describe('formatters', () => {
  it('groups catalogue counts in the selected language', ({ onTestFinished }) => {
    onTestFinished(() => setLanguage('en'))
    setLanguage('sk')
    expect(formatSupplierStat(12500)).toBe((12500).toLocaleString('sk'))
  })

  it('shows a count not loaded yet as a dash, never 0', () => {
    expect(formatSupplierStat(null)).toBe('--')
    expect(formatSupplierStat(undefined as unknown as null)).toBe('--')
    expect(formatSupplierStat(0)).toBe('0')
    expect(formatSupplierStat(1249)).toBe((1249).toLocaleString())
  })

  it('says Never for a supplier not scraped yet', () => {
    expect(formatSupplierDate(undefined)).toBe('Never')
    expect(formatSupplierDate('')).toBe('Never')
    const at = '2026-12-01T09:30:00Z'
    expect(formatSupplierDate(at)).toBe('1 Dec 2026, 09:30')
  })

  it('colours a scrape log by status, unknown as running', () => {
    const log = (status: string) => ({ status }) as any
    // The server's own words (#690); 'completed' was never one of them.
    expect(scraperLogStatusClass(log('success'))).toContain('bg-good/15')
    expect(scraperLogStatusClass(log('partial'))).toContain('bg-warn/15')
    expect(scraperLogStatusClass(log('failed'))).toContain('bg-bad/15')
    expect(scraperLogStatusClass(log('interrupted'))).toContain('bg-muted')
    expect(scraperLogStatusClass(log('unavailable'))).toContain('bg-muted')
    expect(scraperLogStatusClass(log('running'))).toContain('bg-water/15')
    expect(scraperLogStatusClass(log('queued'))).toBe(scraperLogStatusClass(log('running')))
  })
})
