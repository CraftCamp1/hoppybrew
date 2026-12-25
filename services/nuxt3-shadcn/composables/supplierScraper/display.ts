/**
 * How the supplier pages show a match status, a price and a country.
 *
 * Internal to `composables/useSupplierScraper`, which is the public face of
 * these modules and holds their types. This folder is not auto-imported by
 * Nuxt (only the top level of `composables/` is).
 */
import { uiLocale, tx } from '@/lib/translate'

export function supplierDisplayHelpers() {
  // =============================================================================
  // Utility Functions
  // =============================================================================
  
  const getMatchStatusColor = (status: string): string => {
    const colors: Record<string, string> = {
      'pending': 'bg-warn/15 text-foreground',
      'matched': 'bg-good/15 text-foreground',
      'no_match': 'bg-muted text-foreground',
      'low_confidence': 'bg-warn/15 text-foreground',
      'manually_linked': 'bg-neutral/15 text-foreground',
    }
    return colors[status] || colors['pending']
  }
  
  const getMatchStatusLabel = (status: string): string => {
    const labels: Record<string, string> = {
      'pending': tx('Pending'),
      'matched': tx('Matched'),
      'no_match': tx('No Match'),
      'low_confidence': tx('Low Confidence'),
      'manually_linked': tx('Manually Linked'),
    }
    return labels[status] || status
  }
  
  const formatPrice = (price?: number, currency?: string): string => {
    if (price === undefined || price === null) return '-'
    const curr = currency || 'EUR'
    return new Intl.NumberFormat(uiLocale('en-US'), {
      style: 'currency',
      currency: curr,
    }).format(price)
  }
  
  const getCountryFlag = (countryCode: string): string => {
    // Convert country code to flag emoji
    const codePoints = countryCode
      .toUpperCase()
      .split('')
      .map(char => 127397 + char.charCodeAt(0))
    return String.fromCodePoint(...codePoints)
  }

  return { getMatchStatusColor, getMatchStatusLabel, formatPrice, getCountryFlag }
}
