/**
 * Currency conversion composable
 *
 * Shows a price in the currency picked for the app (stored in localStorage),
 * converting from the one it was recorded in.
 *
 * The rates come from the app's own API (`GET /currency/rates`, which asks the
 * ECB and caches each rate for a day), and only for a currency a conversion
 * actually needs: a page where every price is in EUR and EUR is picked asks for
 * nothing. The browser never calls a third party itself (#639: it used to ask
 * api.exchangerate-api.com on every page that converted). Until the answer
 * arrives, and whenever it has no rate, the fixed rates below apply.
 */
import { requestApiJson } from '@/composables/useApi'
import { uiLocale, tx } from '@/lib/translate'

// Exchange rates relative to EUR (base currency)
// These are fallback rates - replaced by the API's where it has one
const DEFAULT_RATES: Record<string, number> = {
  EUR: 1.0,
  CZK: 25.25,    // ~25 CZK per EUR
  USD: 1.08,     // ~1.08 USD per EUR
  GBP: 0.86,     // ~0.86 GBP per EUR
  PLN: 4.31,     // ~4.31 PLN per EUR
  HUF: 407.0,    // ~407 HUF per EUR
  DKK: 7.46,     // ~7.46 DKK per EUR (pegged)
  SEK: 11.20,    // ~11.20 SEK per EUR
  NOK: 11.70,    // ~11.70 NOK per EUR
  CHF: 0.94,     // ~0.94 CHF per EUR
}

/** What `GET /currency/rates` answers: units of each currency per 1 EUR. */
interface ExchangeRatesResponse {
  base: string
  rates: Record<string, number>
}

// Supported currencies for display / entry.
// This is the single source of truth for currency options across the app.
// EUR first (the app's default); USD joined the list in 2.1.1.
export const SUPPORTED_CURRENCIES = [
  { code: 'EUR', name: tx('Euro'), symbol: '€' },
  { code: 'USD', name: tx('US Dollar'), symbol: '$' },
  { code: 'GBP', name: tx('British Pound'), symbol: '£' },
  { code: 'CZK', name: tx('Czech Koruna'), symbol: 'Kč' },
  { code: 'DKK', name: tx('Danish Krone'), symbol: 'kr' },
  { code: 'SEK', name: tx('Swedish Krona'), symbol: 'kr' },
  { code: 'NOK', name: tx('Norwegian Krone'), symbol: 'kr' },
  { code: 'PLN', name: tx('Polish Zloty'), symbol: 'zł' },
  { code: 'HUF', name: tx('Hungarian Forint'), symbol: 'Ft' },
  { code: 'CHF', name: tx('Swiss Franc'), symbol: 'CHF' },
]

/**
 * A currency as a picker lists it: "€ EUR", or just "CHF" for a currency
 * whose symbol is its code (it read "CHF CHF").
 */
export const currencyOptionLabel = (c: { code: string; symbol: string }): string =>
  c.symbol && c.symbol !== c.code ? `${c.symbol} ${c.code}` : c.code

// State - shared across all components using this composable
const exchangeRates = ref<Record<string, number>>({ ...DEFAULT_RATES })
const displayCurrency = ref<string>('EUR')
const ratesLastUpdated = ref<Date | null>(null)
const ratesLoading = ref(false)

// Currencies already asked for in this page session (answered or not), and
// the ones waiting for the next request. One request per batch of codes, so a
// table converting fifty prices asks once.
const requestedCurrencies = new Set<string>(['EUR'])
const pendingCurrencies = new Set<string>()
// The API's URL builder, taken in `useCurrency()` (a component's setup, where
// Nuxt's runtime config is available) rather than in the deferred request.
let buildApiUrl: ((path: string) => string) | null = null

/**
 * Ask the API for the rates of `codes` it has not been asked for yet.
 *
 * Batched to the end of the current task, so every conversion of one render
 * goes out as one request. Fail soft: a refused or failed request leaves the
 * fixed rates in place and is not repeated in this page session.
 */
const requestRates = (codes: string[]) => {
  const fresh = codes.filter(
    (code) => !requestedCurrencies.has(code) && code in DEFAULT_RATES
  )
  if (fresh.length === 0) return
  const startBatch = pendingCurrencies.size === 0
  for (const code of fresh) {
    requestedCurrencies.add(code)
    pendingCurrencies.add(code)
  }
  if (startBatch) queueMicrotask(sendRateRequest)
}

const sendRateRequest = async () => {
  const codes = [...pendingCurrencies].sort()
  pendingCurrencies.clear()
  if (codes.length === 0 || !buildApiUrl) return
  ratesLoading.value = true
  try {
    const answer = await requestApiJson<ExchangeRatesResponse>(
      buildApiUrl(`/currency/rates?currencies=${codes.join(',')}`)
    )
    const updated = { ...exchangeRates.value }
    let changed = false
    for (const code of codes) {
      const rate = answer?.rates?.[code]
      if (typeof rate === 'number' && Number.isFinite(rate) && rate > 0) {
        updated[code] = rate
        changed = true
      }
    }
    if (changed) {
      exchangeRates.value = updated
      ratesLastUpdated.value = new Date()
    }
  } catch (error) {
    console.warn('Exchange rates unavailable, using the fixed ones:', error)
  } finally {
    ratesLoading.value = false
  }
}

export function useCurrency() {
  buildApiUrl ??= useApiConfig().buildUrl

  // Initialize display currency from localStorage
  onMounted(() => {
    if (import.meta.client) {
      const saved = localStorage.getItem('displayCurrency')
      if (saved && SUPPORTED_CURRENCIES.some(c => c.code === saved)) {
        displayCurrency.value = saved
      }
    }
  })

  /**
   * Set the display currency preference
   */
  const setDisplayCurrency = (currency: string) => {
    if (SUPPORTED_CURRENCIES.some(c => c.code === currency)) {
      displayCurrency.value = currency
      if (import.meta.client) {
        localStorage.setItem('displayCurrency', currency)
      }
    }
  }
  
  /**
   * Convert an amount from one currency to another
   */
  const convertCurrency = (amount: number, fromCurrency: string, toCurrency: string): number => {
    if (fromCurrency === toCurrency) return amount

    // The fixed rates answer now; the API's replace them when they arrive,
    // and the price is shown again with them.
    requestRates([fromCurrency, toCurrency])
    const fromRate = exchangeRates.value[fromCurrency] || 1
    const toRate = exchangeRates.value[toCurrency] || 1
    
    // Convert to EUR first, then to target currency
    const inEur = amount / fromRate
    return inEur * toRate
  }
  
  /**
   * Format a price with optional currency conversion
   * @param price - The price value
   * @param originalCurrency - The currency the price is in
   * @param convertToDisplay - Whether to convert to the user's display currency
   */
  const formatPrice = (
    price?: number | null, 
    originalCurrency?: string,
    convertToDisplay: boolean = true
  ): string => {
    if (price === undefined || price === null) return '-'
    
    const fromCurrency = originalCurrency || 'EUR'
    const targetCurrency = convertToDisplay ? displayCurrency.value : fromCurrency
    
    let displayPrice = price
    if (convertToDisplay && fromCurrency !== targetCurrency) {
      displayPrice = convertCurrency(price, fromCurrency, targetCurrency)
    }
    
    return new Intl.NumberFormat(uiLocale('en-US'), {
      style: 'currency',
      currency: targetCurrency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(displayPrice)
  }
  
  /**
   * Format a price showing both original and converted
   */
  const formatPriceWithOriginal = (
    price?: number | null,
    originalCurrency?: string
  ): { display: string; original: string | null; converted: boolean } => {
    if (price === undefined || price === null) {
      return { display: '-', original: null, converted: false }
    }
    
    const fromCurrency = originalCurrency || 'EUR'
    const targetCurrency = displayCurrency.value
    
    if (fromCurrency === targetCurrency) {
      return {
        display: formatPrice(price, fromCurrency, false),
        original: null,
        converted: false
      }
    }
    
    const convertedPrice = convertCurrency(price, fromCurrency, targetCurrency)
    return {
      display: formatPrice(convertedPrice, targetCurrency, false),
      original: formatPrice(price, fromCurrency, false),
      converted: true
    }
  }
  
  /**
   * Get the currency symbol
   */
  const getCurrencySymbol = (code: string): string => {
    const currency = SUPPORTED_CURRENCIES.find(c => c.code === code)
    return currency?.symbol || code
  }
  
  return {
    // State
    displayCurrency: readonly(displayCurrency),
    exchangeRates: readonly(exchangeRates),
    ratesLastUpdated: readonly(ratesLastUpdated),
    ratesLoading: readonly(ratesLoading),
    supportedCurrencies: SUPPORTED_CURRENCIES,
    
    // Actions
    setDisplayCurrency,
    convertCurrency,
    formatPrice,
    formatPriceWithOriginal,
    getCurrencySymbol,
  }
}
