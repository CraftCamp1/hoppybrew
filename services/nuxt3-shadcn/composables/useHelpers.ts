/**
 * Format utilities for consistent formatting across the app. The dates come
 * from `lib/dates.ts`, in the browser's locale (2.1.1).
 */
import { formatDate, formatDateTime, formatTime, type DateInput } from '@/lib/dates'

export function useFormatters() {
  const DEFAULT_LOCALE = 'en-GB'

  /**
   * Generate a batch name from a recipe name and current date. The name is
   * stored, so it keeps one fixed style rather than the browser's.
   */
  function generateBatchName(
    recipeName: string,
    locale: string = DEFAULT_LOCALE
  ): string {
    const date = new Date().toLocaleDateString(locale, {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    })
    return `${recipeName} - ${date}`
  }

  /**
   * Format a number with specified decimal places
   */
  function formatNumber(
    value: number | undefined | null,
    decimals: number = 1
  ): string {
    if (value === undefined || value === null) return 'N/A'
    return value.toFixed(decimals)
  }

  return {
    generateBatchName,
    /** `formatDate` above, with "N/A" for no date as this always said. */
    formatDate: (value: DateInput, locale?: string) => formatDate(value, { locale, empty: 'N/A' }),
    formatDateTime,
    formatTime,
    formatNumber,
  }
}
