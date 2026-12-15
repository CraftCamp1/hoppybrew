/**
 * Plain helpers for the Product Catalog page (pages/products/index.vue):
 * category icons, tooltips, the unit price, search, and the CSV rows.
 *
 * Extracted from the page (#66) unchanged, so the table, the grid and the
 * composables share one copy and it can be tested without mounting anything.
 * Nothing here holds state or makes a request.
 */
import { onRefused } from '@/composables/useApi'
import { toCsv } from '@/lib/csv'
import type { ScrapingSupplier, SupplierProduct } from '~/composables/useSupplierScraper'
import { plural } from '~/lib/plural'
import { formatDate } from '~/lib/dates'

/**
 * What the table and grid need from useCurrency and useSupplierScraper to
 * print a product. The page builds it once; the children do not call those
 * composables themselves (useCurrency would fetch exchange rates again).
 */
export interface ProductCatalogFormatters {
  displayCurrency: string
  formatPrice: (price?: number | null, originalCurrency?: string) => string
  formatPriceWithOriginal: (
    price?: number | null,
    originalCurrency?: string
  ) => { display: string; original: string | null; converted: boolean }
  getCountryFlag: (countryCode: string) => string
  getMatchStatusColor: (status: string) => string
  getMatchStatusLabel: (status: string) => string
}

// These two screens name a refused request by its status alone ("HTTP 500").
export const refusedAsStatus = onRefused((error): never => {
  throw new Error(`HTTP ${error.status}`)
})

// Category icons mapping
const CATEGORY_ICONS: Record<string, { icon: string; color: string }> = {
  malt: { icon: 'lucide:wheat', color: 'text-amber-600 dark:text-amber-400' },
  fermentable: { icon: 'lucide:wheat', color: 'text-amber-600 dark:text-amber-400' },
  hop: { icon: 'lucide:hop', color: 'text-green-600 dark:text-green-400' },
  hops: { icon: 'lucide:hop', color: 'text-green-600 dark:text-green-400' },
  yeast: { icon: 'lucide:circle-dot', color: 'text-purple-600 dark:text-purple-400' },
  misc: { icon: 'lucide:flask-conical', color: 'text-teal-600 dark:text-teal-400' },
  adjunct: { icon: 'lucide:package', color: 'text-orange-600 dark:text-orange-400' },
  equipment: { icon: 'lucide:wrench', color: 'text-gray-600 dark:text-gray-400' },
  default: { icon: 'lucide:package', color: 'text-muted-foreground' },
}

// Get icon for category. Read through `normalizeProductCategory`, so the
// scrapers' "fermentable" gets the wheat like a hand-made "malt" (#528).
export const productCategoryIcon = (category: string | undefined) => {
  if (!category) return CATEGORY_ICONS.default
  const key = category.toLowerCase().trim()
  return (
    CATEGORY_ICONS[key] ||
    CATEGORY_ICONS[normalizeProductCategory(key)] ||
    CATEGORY_ICONS.default
  )
}

/** The tinted tile behind a category icon, picked by the icon's colour. */
export const productCategoryIconBackground = (category: string | undefined): string => {
  const color = productCategoryIcon(category).color
  return color.includes('amber')
    ? 'bg-amber-100 dark:bg-amber-900/30'
    : color.includes('green')
      ? 'bg-green-100 dark:bg-green-900/30'
      : color.includes('purple')
        ? 'bg-purple-100 dark:bg-purple-900/30'
        : color.includes('teal')
          ? 'bg-teal-100 dark:bg-teal-900/30'
          : 'bg-muted'
}

// Get stock status tooltip
export const productStockTooltip = (product: SupplierProduct): string => {
  const lastSeen = formatDate(product.last_seen_at, { empty: 'Unknown' })
  if (product.in_stock) {
    return `Product was in stock when last scraped (${lastSeen}). Check supplier website for current availability.`
  }
  return `Product was out of stock when last scraped (${lastSeen}). Check supplier website for current availability.`
}

// Get match status tooltip
export const matchStatusTooltip = (status: string): string => {
  const tooltips: Record<string, string> = {
    pending: 'Product has not been matched to a library item yet. Use "Match All" or manually link it.',
    matched: 'Product is linked to a library item (fermentable, hop, yeast, or misc).',
    no_match: 'No suitable library item was found. You may need to add it to the library first.',
    low_confidence: 'A match was found but with low confidence. Please review and confirm.',
    manually_linked: 'Product was manually linked to a library item by a user.',
  }
  return tooltips[status] || 'Unknown status'
}

// Format last seen date
export const formatLastSeen = (dateStr?: string, now: Date = new Date()): string => {
  if (!dateStr) return 'Never'
  const date = new Date(dateStr)
  const diffDays = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24))

  if (diffDays === 0) return 'Today'
  if (diffDays === 1) return 'Yesterday'
  if (diffDays < 7) return `${diffDays} days ago`
  if (diffDays < 30) return `${plural(Math.floor(diffDays / 7), 'week')} ago`
  return formatDate(date)
}

/**
 * Price per kg, converted to the display currency by `formatPrice`.
 */
export const productUnitPrice = (
  product: SupplierProduct,
  formatPrice: ProductCatalogFormatters['formatPrice']
): { price: number | null; unit: string; display: string } => {
  // Use backend-calculated price_per_unit if available
  if (product.price_per_unit && product.package_unit) {
    // Backend provides price per unit (e.g., per gram), convert to /kg for display
    const pricePerKg = product.price_per_unit * 1000
    const formattedPrice = formatPrice(pricePerKg, product.currency || 'EUR')
    return {
      price: pricePerKg,
      unit: '/kg',
      display: `${formattedPrice}/kg`,
    }
  }

  if (!product.price || !product.package_size) {
    return { price: null, unit: '', display: '-' }
  }

  // Parse package_size - could be "1000", "1 kg", "500g", etc.
  const sizeStr = product.package_size.toString().toLowerCase().trim()
  let sizeInGrams: number | null = null

  // Try to extract number and unit
  const match = sizeStr.match(/^([\d.,]+)\s*(kg|g|ml|l|oz|lb)?$/i)
  if (match) {
    const value = parseFloat(match[1].replace(',', '.'))
    const unit = (match[2] || product.package_unit || 'g').toLowerCase()

    switch (unit) {
      case 'kg':
        sizeInGrams = value * 1000
        break
      case 'g':
        sizeInGrams = value
        break
      case 'l':
        sizeInGrams = value * 1000 // treat 1L as 1000ml
        break
      case 'ml':
        sizeInGrams = value
        break
      case 'lb':
        sizeInGrams = value * 453.592
        break
      case 'oz':
        sizeInGrams = value * 28.3495
        break
      default:
        sizeInGrams = value // assume grams if no unit
    }
  }

  if (!sizeInGrams || sizeInGrams <= 0) {
    return { price: null, unit: '', display: '-' }
  }

  // Calculate price per kg for comparison
  const pricePerKg = (product.price / sizeInGrams) * 1000

  // Format with currency conversion
  const formattedPrice = formatPrice(pricePerKg, product.currency || 'EUR')

  return {
    price: pricePerKg,
    unit: '/kg',
    display: `${formattedPrice}/kg`,
  }
}

/**
 * The match statuses offered in the filter: every value `match_status` can
 * hold (#528). "needs_review" used to be here, but it is not a status -- the
 * API has a separate `needs_review` flag for pending and low-confidence
 * products -- so filtering by it always came back empty, under its raw name.
 */
export const PRODUCT_MATCH_STATUSES = [
  'pending',
  'matched',
  'low_confidence',
  'manually_linked',
  'no_match',
]

function normalizeText(value: string): string {
  return value.toLowerCase().replace(/\s+/g, ' ').trim()
}

function productAliases(product: SupplierProduct): string[] {
  const raw: unknown = product?.product_data?.aliases
  if (Array.isArray(raw)) return raw.filter((a) => typeof a === 'string')
  return []
}

/** Does the product match every word of the search (name, maker, aliases, description)? */
export function productMatchesSearch(product: SupplierProduct, query: string): boolean {
  const q = normalizeText(query)
  if (!q) return true

  const haystack = normalizeText(
    [
      product.name,
      product.manufacturer,
      product.description,
      ...productAliases(product),
    ]
      .filter(Boolean)
      .join(' ')
  )

  // Token match (all tokens must be present) to handle queries like "pale ale malt"
  const tokens = q.split(' ').filter(Boolean)
  return tokens.every((t) => haystack.includes(t))
}

/**
 * The category the scrapers store malts under, and so the one the Malts card
 * filters by (#528). Checked against the live catalogue on 10 Dec 2026: all 59
 * malts are "fermentable"; no product is "malt".
 */
export const PRODUCT_MALT_CATEGORY = 'fermentable'

/**
 * Singular, lower-case category, so "Hops" and "hop" filter alike. A malt is
 * a fermentable: the Add Product form used to save "malt" while the scrapers
 * save "fermentable", so both read as `PRODUCT_MALT_CATEGORY` (#528).
 */
export const normalizeProductCategory = (category: string | undefined): string => {
  const c = (category || '').toLowerCase().trim()
  const map: Record<string, string> = {
    hops: 'hop',
    hop: 'hop',
    malts: PRODUCT_MALT_CATEGORY,
    malt: PRODUCT_MALT_CATEGORY,
    grain: PRODUCT_MALT_CATEGORY,
    grains: PRODUCT_MALT_CATEGORY,
    yeasts: 'yeast',
    yeast: 'yeast',
    miscs: 'misc',
    misc: 'misc',
    fermentables: PRODUCT_MALT_CATEGORY,
    fermentable: PRODUCT_MALT_CATEGORY,
  }
  return map[c] || c
}

/** How many products the filter for `category` would list. */
export const countProductsInCategory = (
  products: SupplierProduct[],
  category: string
): number => {
  const wanted = normalizeProductCategory(category)
  return products.filter((p) => normalizeProductCategory(p.category) === wanted).length
}

/**
 * The size a grouped-view variant is sold in, with its unit (#528). The
 * scrapers store "1" + "kg" in two columns; the view used to print only the
 * "1". A size that already carries its unit ("5 kg") is left as it is.
 */
export const variantSizeLabel = (variant: {
  package_size?: string | number | null
  package_unit?: string | null
}): string => {
  const size = variant.package_size == null ? '' : String(variant.package_size).trim()
  if (!size) return '—'
  const unit = (variant.package_unit || '').trim()
  if (!unit || /[a-z]/i.test(size)) return size
  return `${size} ${unit}`
}

/** The supplier's name, or "Unknown". */
export const supplierNameFor = (suppliers: ScrapingSupplier[], supplierId: number) => {
  return suppliers.find((s) => s.id === supplierId)?.name || 'Unknown'
}

const CSV_HEADERS = ['ID', 'Name', 'Manufacturer', 'Category', 'Price', 'Currency', 'In Stock', 'Supplier', 'Match Status', 'Product URL']

/**
 * The catalogue CSV the Export buttons download, through `toCsv` (#550): a
 * price of 0 is `0` (`p.price || ''` wrote it as nothing, the same as no
 * price), a missing value is an empty field, and every field -- category,
 * supplier and URL included -- is quoted when it holds a comma, a quote or a
 * line break. Only name and manufacturer used to be, so "Malt, base" as a
 * category shifted every column after it.
 */
export function productsToCsv(
  products: SupplierProduct[],
  supplierName: (supplierId: number) => string
): string {
  const rows = products.map((p) => [
    p.id,
    p.name,
    p.manufacturer,
    p.category,
    p.price,
    p.currency || 'EUR',
    p.in_stock ? 'Yes' : 'No',
    supplierName(p.supplier_id),
    p.match_status || 'pending',
    p.product_url,
  ])
  return toCsv([CSV_HEADERS, ...rows])
}

/** Hand the browser a CSV file to save. */
export function downloadCsv(csvContent: string, filename: string) {
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
}
