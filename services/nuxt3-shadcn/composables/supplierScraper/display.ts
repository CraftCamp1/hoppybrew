/**
 * How the supplier pages show a match status, a price and a country.
 *
 * Internal to `composables/useSupplierScraper`, which is the public face of
 * these modules and holds their types. This folder is not auto-imported by
 * Nuxt (only the top level of `composables/` is).
 */

export function supplierDisplayHelpers() {
  // =============================================================================
  // Utility Functions
  // =============================================================================
  
  const getMatchStatusColor = (status: string): string => {
    const colors: Record<string, string> = {
      'pending': 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
      'matched': 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
      'no_match': 'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400',
      'low_confidence': 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400',
      'manually_linked': 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400',
    }
    return colors[status] || colors['pending']
  }
  
  const getMatchStatusLabel = (status: string): string => {
    const labels: Record<string, string> = {
      'pending': 'Pending',
      'matched': 'Matched',
      'no_match': 'No Match',
      'low_confidence': 'Low Confidence',
      'manually_linked': 'Manually Linked',
    }
    return labels[status] || status
  }
  
  const formatPrice = (price?: number, currency?: string): string => {
    if (price === undefined || price === null) return '-'
    const curr = currency || 'EUR'
    return new Intl.NumberFormat('en-US', {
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
