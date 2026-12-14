/**
 * A product's size variants and the size and price of one package of it.
 *
 * Internal to `composables/packageSuggestion`, which re-exports what callers
 * use. This folder is not auto-imported by Nuxt (only the top level of
 * `composables/` is). Moved out of packageSuggestion.ts unchanged (#66).
 */
import { convertUnits, estimateSupplierCost, packageSizeIn } from '@/composables/supplierCost'

/** The catalogue fields this file reads (a subset of `SupplierProductLite`). */
export interface PackagedProduct {
  id: number
  supplier_id: number
  name: string
  category?: string | null
  price?: number | null
  currency?: string
  package_size?: string | null
  package_unit?: string | null
  package_size_value?: number | null
  price_per_unit?: number | null
}

// ---------------------------------------------------------------------------
// Size variants: the same rule as services/backend/modules/product_variants.py
// ---------------------------------------------------------------------------

// `\b` in Python is Unicode-aware and in JavaScript it is not, so the word
// boundaries are spelled out: "š200g" is one word in both.
const NOT_WORD_BEFORE = '(?<![\\p{L}\\p{N}_])'
const NOT_WORD_AFTER = '(?![\\p{L}\\p{N}_])'
const SIZE_UNITS = 'kg|g|mg|l|ml|cl|ks|ct|pcs?|pieces?|szt|x'

/** A size token in a product name: "1 kg", "500G", "11,5 g", "3 x". */
const sizeTokenRe = () =>
  new RegExp(
    `${NOT_WORD_BEFORE}(\\d+(?:[.,]\\d+)?)\\s*(${SIZE_UNITS})${NOT_WORD_AFTER}`,
    'giu'
  )

const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * A product's name without its size, lower-cased: "Pilsner Malt 1 kg" and
 * "Pilsner Malt 500 g" are both "pilsner malt". Mirrors
 * `normalize_base_name` in services/backend/modules/product_variants.py --
 * change both together.
 */
export function normalizeBaseName(name: string | null | undefined, packageSize?: string | null): string {
  let base = String(name ?? '').trim()
  base = base.replace(sizeTokenRe(), ' ')
  const size = String(packageSize ?? '').trim()
  if (size) {
    base = base.replace(
      new RegExp(`${NOT_WORD_BEFORE}${escapeRegExp(size)}${NOT_WORD_AFTER}`, 'giu'),
      ' '
    )
  }
  base = base.replace(/[-–—,:]+/g, ' ')
  return base.replace(/\s+/g, ' ').trim().toLowerCase()
}

/**
 * Every size the supplier sells `product` in, `product` included: the rows of
 * the same supplier and category whose base name is the same.
 */
export function sizeVariantsOf<T extends PackagedProduct>(product: T, catalog: readonly T[]): T[] {
  const base = normalizeBaseName(product.name, product.package_size)
  const category = product.category ?? null
  const variants = catalog.filter(
    (p) =>
      p.supplier_id === product.supplier_id &&
      (p.category ?? null) === category &&
      normalizeBaseName(p.name, p.package_size) === base
  )
  return variants.some((p) => p.id === product.id) ? variants : [product, ...variants]
}

// ---------------------------------------------------------------------------
// Package size of one product
// ---------------------------------------------------------------------------

/** Where a package size came from. */
export type PackageSizeSource = 'catalog' | 'name'

const NAME_UNITS: Record<string, { unit: string; factor: number }> = {
  kg: { unit: 'kg', factor: 1 },
  g: { unit: 'g', factor: 1 },
  mg: { unit: 'mg', factor: 1 },
  l: { unit: 'l', factor: 1 },
  ml: { unit: 'ml', factor: 1 },
  cl: { unit: 'ml', factor: 10 },
  ks: { unit: 'pcs', factor: 1 },
  pc: { unit: 'pcs', factor: 1 },
  pcs: { unit: 'pcs', factor: 1 },
  piece: { unit: 'pcs', factor: 1 },
  pieces: { unit: 'pcs', factor: 1 },
  szt: { unit: 'pcs', factor: 1 },
  ct: { unit: 'pcs', factor: 1 },
}

/**
 * The package size written in a product's name ("Simcoe pelety 2023 – 100G"
 * -> 100 g), or null when the name holds no size, or more than one different
 * size ("100G/0,40€ – 500G"), or a multipack ("3 x 100g").
 */
export function sizeFromName(name: string | null | undefined): { value: number; unit: string } | null {
  const found: { value: number; unit: string }[] = []
  for (const match of String(name ?? '').matchAll(sizeTokenRe())) {
    const unit = match[2].toLowerCase()
    if (unit === 'x') return null
    const known = NAME_UNITS[unit]
    if (!known) return null
    const value = Number(match[1].replace(',', '.')) * known.factor
    if (!(value > 0)) return null
    found.push({ value, unit: known.unit })
  }
  if (found.length === 0) return null
  const [first] = found
  const same = found.every((f) => convertUnits(f.value, f.unit, first.unit) === first.value)
  return same ? first : null
}

/**
 * One package of `product`, in `unit`: the catalogue's `package_size_value`
 * when it has one, else the size written in the name; null when neither is
 * there or neither converts to `unit` (a size in g for an amount in tsp).
 */
export function packageSizeOf(
  product: PackagedProduct,
  unit: string
): { size: number; source: PackageSizeSource } | null {
  const stored = packageSizeIn(product, unit)
  if (stored != null && stored > 0) return { size: stored, source: 'catalog' }
  const written = sizeFromName(product.name)
  if (!written) return null
  const size = convertUnits(written.value, written.unit, unit)
  return size != null && size > 0 ? { size, source: 'name' } : null
}

/**
 * The price of one package: its `price`, else its price per unit times its
 * size; null when it has neither.
 */
export function packagePrice(product: PackagedProduct, size: number, unit: string): number | null {
  if (product.price != null && Number.isFinite(Number(product.price))) return Number(product.price)
  return estimateSupplierCost(product, size, unit)
}
