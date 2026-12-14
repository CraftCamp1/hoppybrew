import { afterEach, describe, expect, it, vi } from 'vitest'
import { formatStockDate, formatStockDateTime } from '@/composables/inventoryManage'
import { useFormatters } from '@/composables/useHelpers'

/**
 * #776: the inventory pages printed dates in the browser's own locale, so an
 * en-US browser showed 11/22/2026 while the batch pages show 22/11/2026. They
 * now print them as the batch pages do, whatever the browser's locale.
 */
describe('inventory dates (#776)', () => {
  const realToLocaleDateString = Date.prototype.toLocaleDateString
  const realToLocaleString = Date.prototype.toLocaleString
  const realToLocaleTimeString = Date.prototype.toLocaleTimeString

  // A browser set to US English: a call that names no locale gets en-US.
  const asUsBrowser = () => {
    const pin =
      (real: (...a: any[]) => string) =>
      function (this: Date, locales?: Intl.LocalesArgument, options?: Intl.DateTimeFormatOptions) {
        return real.call(this, locales ?? 'en-US', options)
      }
    vi.spyOn(Date.prototype, 'toLocaleDateString').mockImplementation(pin(realToLocaleDateString))
    vi.spyOn(Date.prototype, 'toLocaleString').mockImplementation(pin(realToLocaleString))
    vi.spyOn(Date.prototype, 'toLocaleTimeString').mockImplementation(pin(realToLocaleTimeString))
  }

  afterEach(() => vi.restoreAllMocks())

  it('prints a date day first, as the batch pages do, in a US-English browser', () => {
    asUsBrowser()
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe('22/11/2026')
    expect(formatStockDate('2026-11-22T12:00:00Z')).toBe(
      useFormatters().formatDate('2026-11-22T12:00:00Z'),
    )
  })

  it('prints a date and time day first, on a 24-hour clock', () => {
    asUsBrowser()
    expect(formatStockDateTime('2026-11-22T14:30:00Z')).toBe('22/11/2026, 14:30')
  })

  it('still prints a dash for no date', () => {
    expect(formatStockDate(undefined)).toBe('–')
    expect(formatStockDateTime(undefined)).toBe('–')
  })
})
