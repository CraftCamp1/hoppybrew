/**
 * Bare dates west of Greenwich (#628, point 8).
 *
 * `new Date('2027-03-15')` is midnight UTC, which in Los Angeles is the
 * afternoon of the 14th: a `date` column read that way, or a brew date stored
 * as `...T00:00:00Z`, showed a day early for anyone west of Greenwich. The
 * suite runs under `TZ=UTC`, where it cannot happen, so this file pins Los
 * Angeles. Node re-reads TZ when it changes.
 */
import { mount } from '@vue/test-utils'
import { afterAll, afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import ProductInventoryCard from '@/components/products/detail/ProductInventoryCard.vue'
import { calendarDay, localDate } from '@/composables/calendarDay'
import { useBeerStyleSelection } from '@/composables/useBeerStyleSelection'
import { useProductCsvExport } from '@/composables/useProductCsv'
import { buildBatchEvents } from '@/composables/useBrewCalendarEvents'
import { useInventoryLedger } from '@/composables/useInventoryLedger'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const ORIGINAL_TZ = process.env.TZ
process.env.TZ = 'America/Los_Angeles'

afterAll(() => {
  if (ORIGINAL_TZ === undefined) delete process.env.TZ
  else process.env.TZ = ORIGINAL_TZ
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('west of Greenwich', () => {
  it('runs in Los Angeles', () => {
    expect(new Date('2027-03-15').getDate()).toBe(14)
  })

  it('localDate reads a stored day as that day at local midnight', () => {
    for (const value of ['2027-03-15', '2027-03-15T00:00:00Z', '2027-03-15T00:00:00']) {
      const day = localDate(value)!
      expect([day.getFullYear(), day.getMonth(), day.getDate()]).toEqual([2027, 2, 15])
      expect([day.getHours(), day.getMinutes()]).toEqual([0, 0])
    }
    // Any other instant is the reader's day: 06:30Z on the 15th is 23:30 on the
    // 14th here (summer time from the 14th).
    expect(localDate('2027-03-15T06:30:00Z')!.getDate()).toBe(14)
    expect(localDate(null)).toBeNull()
    expect(localDate('')).toBeNull()
    expect(localDate('not a date')).toBeNull()
  })

  it('shows a product item’s expiry on its own day', () => {
    const stubs = { Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }
    const wrapper = mount(ProductInventoryCard, {
      props: {
        items: [{ id: 4, name: 'Sack A', category: 'fermentable', current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-03-16' }],
        loading: false,
        error: null,
        summary: { totalStock: 25000, unit: 'g', nearestExpiry: '2027-03-15' },
      } as any,
      global: { stubs },
    })
    expect(wrapper.text()).toContain('Nearest expiry: 15 Mar 2027')
    expect(wrapper.text()).toContain('16 Mar 2027')
    expect(wrapper.text()).not.toContain('14 Mar 2027')
  })

  it('puts the brew-cycle events on the brew date the batch has', () => {
    for (const brew_date of ['2026-10-01', '2026-10-01T00:00:00Z']) {
      const events = buildBatchEvents([{ id: 1, batch_name: 'Planned IPA', brew_date }], {})
      const dateOf = (type: string) => events.find((e) => e.type === type)?.date
      expect(dateOf('brew-day')).toBe('2026-10-01')
      expect(dateOf('dry-hop')).toBe('2026-10-06')
      expect(dateOf('cold-crash')).toBe('2026-10-15')
    }
  })

  it('names a CSV export after the brewer’s day, not the UTC one', () => {
    // 05:00Z on the 10th is 21:00 on the 9th in Los Angeles.
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-10T05:00:00Z'))
    expect(calendarDay(new Date())).toBe('2026-12-09')

    const downloads: string[] = []
    vi.stubGlobal('Blob', class {})
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      downloads.push(this.download)
    })
    ;(URL as unknown as { createObjectURL: () => string }).createObjectURL = vi.fn(() => 'blob:x')

    const styles = useBeerStyleSelection(ref([{ id: 1, name: 'Stout' }] as never[]), () => 'BJCP')
    styles.exportToCsv()

    const products = useProductCsvExport({
      filteredProducts: ref([] as SupplierProduct[]),
      selectedProducts: ref(new Set<number>()),
      supplierName: () => '',
    })
    products.exportToCsv()

    expect(downloads).toEqual(['beer_styles_2026-12-09.csv', 'product_catalog_2026-12-09.csv'])
  })
})

describe('the stock reads send the brewer’s day', () => {
  it('on the item list, one item and the inventory dashboard', async () => {
    // 05:00Z on the 10th is the evening of the 9th here; the server's UTC
    // day would judge a lot expiring on the 9th as gone off.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-10T05:00:00Z'))
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      urls.push(String(url).replace(/^.*\/api/, ''))
      return new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })
    }))
    ;(globalThis as Record<string, unknown>).useRuntimeConfig = () => ({ public: { apiBase: '/api' } })
    const ledger = useInventoryLedger()
    await ledger.fetchStockItems({ product_id: 1 })
    await ledger.fetchStockItem(4, true)
    await ledger.fetchDashboard()
    expect(urls).toEqual([
      '/inventory/items?product_id=1&today=2026-12-09',
      '/inventory/items/4?include_transactions=true&today=2026-12-09',
      '/inventory/dashboard?today=2026-12-09',
    ])
  })
})
