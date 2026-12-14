/**
 * Pure helpers for the product view page (pages/products/[id]/index.vue): the
 * category icon, the alias list, whether a product's details need a refresh,
 * the linked-inventory summary, the latest price change and the date format.
 *
 * Extracted from pages/products/[id]/index.vue (#66).
 */
import type { SupplierProduct } from '~/composables/useSupplierScraper'

export interface ProductCategoryIcon {
  icon: string
  color: string
  bg: string
}

const CATEGORY_ICONS: Record<string, ProductCategoryIcon> = {
  malt: { icon: 'lucide:wheat', color: 'text-amber-600 dark:text-amber-400', bg: 'bg-amber-100 dark:bg-amber-900/30' },
  hop: { icon: 'lucide:hop', color: 'text-green-600 dark:text-green-400', bg: 'bg-green-100 dark:bg-green-900/30' },
  hops: { icon: 'lucide:hop', color: 'text-green-600 dark:text-green-400', bg: 'bg-green-100 dark:bg-green-900/30' },
  yeast: { icon: 'lucide:circle-dot', color: 'text-purple-600 dark:text-purple-400', bg: 'bg-purple-100 dark:bg-purple-900/30' },
  misc: { icon: 'lucide:flask-conical', color: 'text-teal-600 dark:text-teal-400', bg: 'bg-teal-100 dark:bg-teal-900/30' },
  adjunct: { icon: 'lucide:package', color: 'text-orange-600 dark:text-orange-400', bg: 'bg-orange-100 dark:bg-orange-900/30' },
  default: { icon: 'lucide:package', color: 'text-muted-foreground', bg: 'bg-muted' },
}

/** The icon and colours shown in place of a missing product image. */
export const productDetailCategoryIcon = (category: string | undefined): ProductCategoryIcon => {
  if (!category) return CATEGORY_ICONS.default
  const key = category.toLowerCase()
  return CATEGORY_ICONS[key] || CATEGORY_ICONS.default
}

/** The product's own aliases (`product_data.aliases`), trimmed, blanks dropped. */
export function editableProductAliases(value: SupplierProduct | null): string[] {
  const raw = (value as { product_data?: { aliases?: unknown } } | null)?.product_data?.aliases
  if (!Array.isArray(raw)) return []
  return raw
    .filter((a): a is string => typeof a === 'string')
    .map((a) => a.trim())
    .filter(Boolean)
}

/**
 * `current` with the comma-separated aliases in `input` added: trimmed, a
 * case-insensitive duplicate skipped, sorted. `current` itself is not changed.
 */
export function mergeProductAliases(current: string[], input: string): string[] {
  const candidates = input
    .split(',')
    .map((a) => a.trim())
    .filter(Boolean)

  const existing = new Set(current.map((a) => a.toLowerCase()))
  const next = [...current]

  for (const alias of candidates) {
    const normalized = alias.toLowerCase()
    if (existing.has(normalized)) continue
    existing.add(normalized)
    next.push(alias)
  }

  return next.sort((a, b) => a.localeCompare(b))
}

/** True for a description with Czech letters (one that still needs translating). */
export function looksCzech(text?: string | null): boolean {
  if (!text) return false
  return /[ěščřžýáíéůúňďť]/i.test(text)
}

/** True for no image, an inline data image, an SVG or a shop's placeholder. */
export function isBadImageUrl(url?: string | null): boolean {
  if (!url) return true
  const u = String(url).trim().toLowerCase()
  if (!u) return true
  if (u.includes('data:image') || u.startsWith('data:')) return true
  if (u.endsWith('.svg')) return true
  if (u.includes('woocommerce-placeholder') || u.includes('placeholder')) return true
  return false
}

/**
 * Whether the page should ask the server to re-read the product page once:
 * image, description or package size missing, a bad image, or a Czech
 * description.
 */
export function productNeedsDetailRefresh(data: SupplierProduct): boolean {
  const missingDetails = !data.image_url || !data.description || !data.package_size
  return missingDetails || isBadImageUrl(data.image_url) || looksCzech(data.description)
}

/** What the summary reads of a linked inventory item (a ledger StockItem). */
export interface ProductStockFigures {
  current_stock?: number | string | null
  current_stock_unit?: string | null
  default_unit?: string | null
  nearest_expiry?: string | null
}

/**
 * The total on hand (in the first item's unit) and the nearest expiry across
 * the linked items, or null when there are none.
 */
export function linkedInventorySummary(items: ProductStockFigures[]) {
  if (!items.length) return null
  const totalStock = items.reduce((sum, item) => sum + (Number(item.current_stock) || 0), 0)
  const unit = items[0]?.current_stock_unit || items[0]?.default_unit || ''
  const nearestExpiry = items
    .map((i) => i.nearest_expiry)
    .filter(Boolean)
    .sort((a, b) => new Date(a as string).getTime() - new Date(b as string).getTime())[0]
  return { totalStock, unit, nearestExpiry }
}

export interface PriceRecord {
  price: number
  currency: string
  recorded_at: string
}

/** The change from the previous price to the latest (newest first), or null. */
export function latestPriceChange(history: PriceRecord[]) {
  if (history.length < 2) return null
  const latest = history[0].price
  const previous = history[1].price
  const change = latest - previous
  const percentage = ((change / previous) * 100).toFixed(1)
  return {
    amount: change,
    percentage,
    isIncrease: change > 0,
  }
}

/** A date and time as "Dec 1, 2026, 10:30 AM", or "N/A". */
export const formatProductDate = (dateStr: string | undefined) => {
  if (!dateStr) return 'N/A'
  return new Date(dateStr).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}
