/**
 * Pure helpers for the Supplier Management page (pages/suppliers.vue): the
 * empty add-supplier form, the default scraper configuration, the country
 * options and the small formatters its cards and dialogs share.
 *
 * Extracted from pages/suppliers.vue (#66).
 */
import type {
  MatchAllResult,
  ScraperConfiguration,
  ScraperLog,
  SupplierDeleteImpact,
} from '~/composables/useSupplierScraper'
import { plural } from '~/lib/plural'
import { formatDateTime } from '~/lib/dates'
import { currencyOptionLabel } from '@/composables/useCurrency'

/** What the Add Supplier dialog edits. */
export interface NewSupplierForm {
  name: string
  website_url: string
  country_code: string
  currency: string
  contact_email: string
  contact_phone: string
  notes: string
  is_active: boolean
}

/** A fresh Add Supplier form: Slovakia, EUR, active. */
export const emptySupplierForm = (): NewSupplierForm => ({
  name: '',
  website_url: '',
  country_code: 'SK',
  currency: 'EUR',
  contact_email: '',
  contact_phone: '',
  notes: '',
  is_active: true,
})

/**
 * The scraper configuration a supplier without one starts from: generic CSS
 * selectors, numbered pages up to 10, 3 s between requests.
 */
export const defaultScraperConfig = (
  baseUrl: string
): Partial<ScraperConfiguration> => ({
  scraper_type: 'generic',
  base_url: baseUrl,
  selectors: {
    product_card: '.product-item',
    product_name: 'h2, .product-name, .title',
    price: '.price, .product-price',
    product_url: 'a',
    image: 'img',
    specs: {},
  },
  pagination_config: {
    type: 'numbered_pages',
    max_pages: 10,
  },
  rate_limit_seconds: 3,
  is_active: true,
})

/** The countries a supplier can be in. */
export const SUPPLIER_COUNTRY_OPTIONS = [
  { value: 'SK', label: '🇸🇰 Slovakia' },
  { value: 'CZ', label: '🇨🇿 Czech Republic' },
  { value: 'DE', label: '🇩🇪 Germany' },
  { value: 'BE', label: '🇧🇪 Belgium' },
  { value: 'US', label: '🇺🇸 United States' },
  { value: 'GB', label: '🇬🇧 United Kingdom' },
]

/** The currency select's options, from useCurrency's supported list. */
export const supplierCurrencyOptions = (
  currencies: readonly { code: string; symbol: string }[]
) => currencies.map((c) => ({ value: c.code, label: currencyOptionLabel(c) }))

/**
 * A count that has not loaded yet is shown as a dash, never as 0: "0 products"
 * and "we do not know yet" are different things to read off a dashboard.
 */
export const formatSupplierStat = (value: number | null) =>
  value === null || value === undefined ? '--' : value.toLocaleString()

/** A scrape time in the app's one format (lib/dates), or "Never". */
export const formatSupplierDate = (dateStr?: string) => formatDateTime(dateStr, { empty: 'Never' })

const SCRAPER_LOG_STATUS_CLASSES: Record<string, string> = {
  running: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400',
  success: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
  partial: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-400',
  failed: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
  interrupted: 'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400',
  // The shop is down or lists nothing; nothing was changed.
  unavailable: 'bg-slate-200 text-slate-800 dark:bg-slate-800/60 dark:text-slate-300',
}

/** The badge colours for a scraper log's status; an unknown one looks running. */
export const scraperLogStatusClass = (log: ScraperLog) =>
  SCRAPER_LOG_STATUS_CLASSES[log.status] || SCRAPER_LOG_STATUS_CLASSES.running

/**
 * What Match All did, for its toast (#600): "Checked 12 products: 5 linked,
 * 3 to review, 4 with no match". It said nothing before.
 */
export const matchAllSummary = (result: MatchAllResult): string =>
  `Checked ${plural(result.total, 'product')}: ${result.auto_linked} linked, ` +
  `${result.needs_review} to review, ${result.no_match} with no match`

/**
 * Match All's threshold (#607 item 4): a match scoring at least this (0-100)
 * is linked without review. `POST /suppliers/{id}/match-all` takes it as the
 * `auto_link_threshold` query parameter and defaults to 90.
 */
export const MATCH_ALL_DEFAULT_THRESHOLD = 90

/**
 * Under this a best match is "no match" whatever the threshold, so a lower
 * threshold would change nothing; the dialog does not offer one.
 */
export const MATCH_ALL_MIN_THRESHOLD = 60

/**
 * The threshold typed in Match All's dialog, or null when it is not one the
 * dialog sends: empty, not a number, or outside 60-100.
 */
export const parseMatchAllThreshold = (value: string | number | null | undefined): number | null => {
  if (value === null || value === undefined || String(value).trim() === '') return null
  const threshold = Number(value)
  if (!Number.isFinite(threshold)) return null
  if (threshold < MATCH_ALL_MIN_THRESHOLD || threshold > 100) return null
  return threshold
}

/** What the Delete Supplier dialog says about a delete's reach (#681). */
export interface SupplierDeleteSummary {
  /** "12 products and 3 scrape logs" */
  takes: string
  /** "40 price records", or null when there are none */
  priceRecords: string | null
  /** The sentence about linked inventory items, or null when there are none */
  stockItems: string | null
  /** The destructive button: it names the price records it takes */
  confirmLabel: string
  /** Offer "Deactivate instead": there is history to keep and it is active */
  canDeactivate: boolean
}

export function supplierDeleteSummary(impact: SupplierDeleteImpact): SupplierDeleteSummary {
  const priceRecords = impact.price_records > 0
    ? plural(impact.price_records, 'price record')
    : null
  const stockItems = impact.stock_items === 1
    ? '1 inventory item keeps its stock but loses the link to its product.'
    : impact.stock_items > 1
      ? `${impact.stock_items} inventory items keep their stock but lose the link to their product.`
      : null
  return {
    takes: `${plural(impact.products, 'product')} and ${plural(impact.scraper_logs, 'scrape log')}`,
    priceRecords,
    stockItems,
    confirmLabel: priceRecords ? `Delete with ${priceRecords}` : 'Delete',
    canDeactivate: priceRecords !== null && impact.is_active,
  }
}
