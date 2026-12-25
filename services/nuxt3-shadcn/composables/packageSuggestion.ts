/**
 * What to order to cover a shortfall, in the packages the supplier sells (#39).
 *
 * The batch planning order dialogs used to suggest a fixed hop size
 * (50/100/250/500/1000 g) or the shortfall rounded up to 0.5 kg, whatever the
 * supplier actually sells. A supplier sells one product in several sizes, each
 * its own catalogue row ("BEST SLAD PŠENIČNÝ 1KG", "... 500G", #134). This
 * file finds a product's size variants, the package size of each, and the
 * cheapest set of packages that covers the shortfall.
 *
 * Pure functions over the catalogue `useSupplierCatalog` already loaded, so
 * they can be tested without a page.
 */
// The size rules live in `packageSuggestion/sizes.ts` and the search in
// `packageSuggestion/combination.ts` (#66); this module re-exports every name
// it always exported, so callers and Nuxt's auto-imports are unchanged.
import { normalizeUnit } from '@/composables/supplierCost'
import { cheapestCombination, EPSILON } from './packageSuggestion/combination'
import {
  packagePrice,
  packageSizeOf,
  sizeVariantsOf,
  type PackagedProduct,
  type PackageSizeSource,
} from './packageSuggestion/sizes'
import { tx } from '@/lib/translate'

export {
  normalizeBaseName,
  sizeVariantsOf,
  sizeFromName,
  packageSizeOf,
  packagePrice,
} from './packageSuggestion/sizes'
export type { PackagedProduct, PackageSizeSource } from './packageSuggestion/sizes'
export { MAX_COMBINATION_STEPS, cheapestCombination } from './packageSuggestion/combination'
export type { PackageOption, PackageCombination } from './packageSuggestion/combination'

// ---------------------------------------------------------------------------
// The suggestion an order dialog shows
// ---------------------------------------------------------------------------

/** Common hop packet sizes, in grams: the fallback when a hop has no size data. */
export const HOP_PACKAGE_SIZES = [50, 100, 250, 500, 1000] as const

export interface PackageLine {
  productId: number
  name: string
  /** One package, in the order's unit. */
  size: number
  count: number
  /** One package's price. */
  price: number | null
  sizeSource: PackageSizeSource
}

/** Nothing is short: stock covers the batch. */
export interface CoveredSuggestion {
  kind: 'covered'
  shortfall: number
  unit: string
}

/** Packages from the supplier's own sizes. */
export interface SupplierSuggestion {
  kind: 'supplier'
  shortfall: number
  unit: string
  lines: PackageLine[]
  /** What the packages add up to, in `unit`. */
  total: number
  /** What they cost; null when the sizes have no prices. */
  cost: number | null
  currency: string
  /** Where the sizes came from: the catalogue, the product names, or both. */
  sizeSource: PackageSizeSource | 'mixed'
  /** Every size the supplier sells this product in, in `unit`, ascending. */
  sizes: number[]
  /** One package's price for each of `sizes`; null when unknown. */
  prices: (number | null)[]
}

/** No size data: a fixed rule, labelled as one. */
export interface FallbackSuggestion {
  kind: 'fallback'
  shortfall: number
  unit: string
  total: number
  /** The rule used: "standard hop sizes", "rounded up to 0.5 kg". */
  rule: string
  /** Why the supplier's sizes were not used. */
  reason: string
}

export type PackageSuggestion = CoveredSuggestion | SupplierSuggestion | FallbackSuggestion

/** The fixed rule an order falls back to, per ingredient. */
export interface FallbackRule {
  /** The amount to order for a shortfall (0 when nothing is short). */
  amount: (shortfall: number) => number
  rule: string
}

/** Hops: the smallest standard size that covers the shortfall. */
export const HOP_FALLBACK: FallbackRule = {
  amount: (shortfall) => {
    if (shortfall <= 0) return HOP_PACKAGE_SIZES[0]
    const largest = HOP_PACKAGE_SIZES[HOP_PACKAGE_SIZES.length - 1]
    return (
      HOP_PACKAGE_SIZES.find((size) => size >= shortfall) ??
      Math.ceil(shortfall / largest) * largest
    )
  },
  rule: tx('standard hop sizes ({0} g)', [HOP_PACKAGE_SIZES.join('/')]),
}

/** Fermentables: the shortfall rounded up to 0.5 kg, at least 0.5 kg. */
export const FERMENTABLE_FALLBACK: FallbackRule = {
  amount: (shortfall) => {
    const rounded = Math.ceil(shortfall * 2 - EPSILON) / 2
    return rounded > 0 ? rounded : 0.5
  },
  rule: tx('rounded up to 0.5 kg'),
}

/** Misc: the amount as it is. */
export const miscFallback = (required: number): FallbackRule => ({
  amount: (shortfall) => (shortfall > 0 ? shortfall : Math.max(1, required || 1)),
  rule: tx('the amount as it is'),
})

/**
 * What to order of `product` to cover `shortfall` (in `unit`): what stock does
 * not cover, or the whole of what a batch needs when the order is for that.
 *
 * The cheapest combination of the sizes the supplier sells it in when any of
 * them has a size; else the fixed `fallback` rule, saying why.
 */
export function suggestPackages<T extends PackagedProduct>(input: {
  product: T | null
  catalog: readonly T[]
  shortfall: number
  unit: string
  fallback: FallbackRule
}): PackageSuggestion {
  const { product, catalog, unit, fallback } = input
  const shortfall = Math.max(0, Number(input.shortfall) || 0)
  if (!(shortfall > EPSILON)) return { kind: 'covered', shortfall: 0, unit }

  const fallbackFor = (reason: string): FallbackSuggestion => ({
    kind: 'fallback',
    shortfall,
    unit,
    total: fallback.amount(shortfall),
    rule: fallback.rule,
    reason,
  })
  if (!product) return fallbackFor(tx('no supplier product picked'))

  const variants = sizeVariantsOf(product, catalog)
    .map((p) => ({ product: p, size: packageSizeOf(p, unit) }))
    .filter((v): v is { product: T; size: { size: number; source: PackageSizeSource } } => v.size != null)
  if (variants.length === 0) {
    return fallbackFor(tx('the supplier lists no package size for {0}', [product.name]))
  }

  // Two rows of the same size: keep the cheaper (an old and a new listing).
  const bySize = new Map<number, (typeof variants)[number] & { price: number | null }>()
  for (const v of variants) {
    const price = packagePrice(v.product, v.size.size, unit)
    const key = Math.round(v.size.size * 1e6)
    const seen = bySize.get(key)
    const cheaper = seen && (seen.price == null || (price != null && price < seen.price))
    if (!seen || cheaper) bySize.set(key, { ...v, price })
  }
  const options = [...bySize.values()]
  const combination = cheapestCombination(
    options.map((o) => ({ size: o.size.size, cost: o.price })),
    shortfall
  )
  if (!combination) return fallbackFor(tx('no usable package size for {0}', [product.name]))

  const lines: PackageLine[] = options
    .map((o, i) => ({
      productId: o.product.id,
      name: o.product.name,
      size: o.size.size,
      count: combination.counts[i],
      price: o.price,
      sizeSource: o.size.source,
    }))
    .filter((line) => line.count > 0)
    .sort((a, b) => b.size - a.size)
  const sources = new Set(lines.map((l) => l.sizeSource))
  const ascending = [...options].sort((a, b) => a.size.size - b.size.size)
  return {
    kind: 'supplier',
    shortfall,
    unit,
    lines,
    total: combination.total,
    cost: combination.cost,
    currency: product.currency || 'EUR',
    sizeSource: sources.size > 1 ? 'mixed' : (lines[0]?.sizeSource ?? 'catalog'),
    sizes: ascending.map((o) => o.size.size),
    prices: ascending.map((o) => o.price),
  }
}

// ---------------------------------------------------------------------------
// Showing it
// ---------------------------------------------------------------------------

const trimNumber = (n: number) => String(Number(n.toFixed(3)))

/** "500 g", "1 kg", "1.5 kg", "250 ml", "2 pcs" for an amount in `unit`. */
export function formatPackageAmount(amount: number, unit: string): string {
  const u = normalizeUnit(unit)
  if (u === 'g' || u === 'kg') {
    const grams = u === 'kg' ? amount * 1000 : amount
    return grams >= 1000 ? `${trimNumber(grams / 1000)} kg` : `${trimNumber(grams)} g`
  }
  if (u === 'ml' || u === 'l') {
    const ml = u === 'l' ? amount * 1000 : amount
    return ml >= 1000 ? `${trimNumber(ml / 1000)} l` : `${trimNumber(ml)} ml`
  }
  return `${trimNumber(amount)} ${unit}`.trim()
}

/** "1 × 1 kg + 1 × 500 g". */
export function describePackages(suggestion: SupplierSuggestion): string {
  return suggestion.lines
    .map((line) => `${line.count} × ${formatPackageAmount(line.size, suggestion.unit)}`)
    .join(' + ')
}

/** Where the suggestion's sizes came from, for the dialog. */
export function describeSource(suggestion: PackageSuggestion): string {
  if (suggestion.kind === 'fallback') {
    return tx('Fallback: {0} — {1}', [suggestion.rule, suggestion.reason])
  }
  if (suggestion.kind === 'covered') return tx('Stock covers the batch')
  const sizes = suggestion.sizes.map((s) => formatPackageAmount(s, suggestion.unit)).join(', ')
  const from =
    suggestion.sizeSource === 'catalog'
      ? tx("the supplier's package sizes")
      : suggestion.sizeSource === 'name'
        ? tx('package sizes read from the product names')
        : tx("the supplier's package sizes (some read from the product names)")
  return tx('From {0}: {1}', [from, sizes])
}

/**
 * The price of `amount` when it is exactly one of the supplier's packages
 * (a size button in the hop dialog), else null.
 */
export function singlePackagePrice(suggestion: PackageSuggestion | null, amount: number): number | null {
  if (suggestion?.kind !== 'supplier') return null
  const i = suggestion.sizes.findIndex((size) => Math.abs(size - Number(amount)) <= Math.max(EPSILON, size * 1e-9))
  return i >= 0 ? suggestion.prices[i] : null
}

/** Whether `amount` is the suggestion's total (so its package cost applies). */
export function isSuggestedAmount(suggestion: PackageSuggestion | null, amount: number): boolean {
  return (
    suggestion?.kind === 'supplier' &&
    Math.abs(Number(amount) - suggestion.total) <= Math.max(EPSILON, suggestion.total * 1e-9)
  )
}
