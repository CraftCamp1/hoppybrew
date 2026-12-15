import { afterEach, describe, expect, it } from 'vitest'
import { formatStockDate, formatStockDateTime } from '@/composables/inventoryManage'
import { useFormatters } from '@/composables/useHelpers'
import { setDefaultDateLocale } from '@/lib/dates'

/**
 * #776: the inventory pages printed dates in the browser's own locale, so an
 * en-US browser showed 11/22/2026 while the batch pages show 22/11/2026.
 * #776 pinned them to the batch pages' DD/MM/YYYY. Since 2.1.1 every page
 * goes through one formatter in the browser's locale (lib/dates), with the
 * month as a word, so the two agree in any browser and never read two ways.
 */
describe('inventory dates (#776, 2.1.1)', () => {
  // A browser set to US English.
  const asUsBrowser = () => setDefaultDateLocale('en-US')

  afterEach(() => setDefaultDateLocale('en-GB'))

  it('prints a date as the batch pages do, in a US-English browser', () => {
    asUsBrowser()
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe('Nov 22, 2026')
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe(
      useFormatters().formatDate('2026-11-22T12:00:00Z'),
    )
  })

  it('prints a date as the batch pages do, in a British browser', () => {
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe('22 Nov 2026')
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe(
      useFormatters().formatDate('2026-11-22T12:00:00Z'),
    )
  })

  it('prints a date and time on the locale’s clock', () => {
    expect(formatStockDateTime('2026-11-22T14:30:00Z')).toBe('22 Nov 2026, 14:30')
    asUsBrowser()
    expect(formatStockDateTime('2026-11-22T14:30:00Z')).toBe('Nov 22, 2026, 02:30 PM')
  })

  it('still prints a dash for no date', () => {
    expect(formatStockDate(undefined)).toBe('–')
    expect(formatStockDateTime(undefined)).toBe('–')
  })
})
