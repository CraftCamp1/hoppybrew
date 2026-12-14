/**
 * What an amount of an ingredient costs from a supplier product (#39).
 *
 * The batch planning "add to shopping list" dialogs estimate a cost from the
 * product picked. That needs two things this file keeps apart from the page so
 * they can be tested:
 *
 *   1. converting the amount the recipe asks for into the unit the product is
 *      priced in, and
 *   2. knowing which unit the product's price per unit is in.
 *
 * (1) used to know kg <-> g only, so anything sold by the litre or by the
 * piece had no estimate at all. (2) used to assume the price per unit was per
 * `package_unit`; it is not -- see `pricePerUnitOf`.
 */

type UnitFamily = 'mass' | 'volume' | 'count' | 'package'

/** Canonical unit -> its family and its size in the family's base unit. */
const UNITS: Record<string, { family: UnitFamily; factor: number }> = {
  mg: { family: 'mass', factor: 0.001 },
  g: { family: 'mass', factor: 1 },
  kg: { family: 'mass', factor: 1000 },
  oz: { family: 'mass', factor: 28.349523125 },
  lb: { family: 'mass', factor: 453.59237 },
  ml: { family: 'volume', factor: 1 },
  l: { family: 'volume', factor: 1000 },
  // One piece is one piece whatever the recipe calls it (a tablet, an item).
  pcs: { family: 'count', factor: 1 },
  // A pack is not a number of pieces: nothing says how many it holds.
  pkg: { family: 'package', factor: 1 },
}

/** The base unit of each family: what `factor` above is measured in. */
const BASE_UNIT: Record<UnitFamily, string> = {
  mass: 'g',
  volume: 'ml',
  count: 'pcs',
  package: 'pkg',
}

const ALIASES: Record<string, string> = {
  milligram: 'mg',
  milligrams: 'mg',
  gram: 'g',
  grams: 'g',
  gr: 'g',
  kilogram: 'kg',
  kilograms: 'kg',
  kgs: 'kg',
  ounce: 'oz',
  ounces: 'oz',
  lbs: 'lb',
  pound: 'lb',
  pounds: 'lb',
  milliliter: 'ml',
  milliliters: 'ml',
  millilitre: 'ml',
  millilitres: 'ml',
  liter: 'l',
  liters: 'l',
  litre: 'l',
  litres: 'l',
  pc: 'pcs',
  piece: 'pcs',
  pieces: 'pcs',
  each: 'pcs',
  ea: 'pcs',
  item: 'pcs',
  items: 'pcs',
  tablet: 'pcs',
  tablets: 'pcs',
  tab: 'pcs',
  tabs: 'pcs',
  pkgs: 'pkg',
  pack: 'pkg',
  packs: 'pkg',
  package: 'pkg',
  packages: 'pkg',
  packet: 'pkg',
  packets: 'pkg',
}

/** "Kg", " g ", "Tablets" -> "kg", "g", "pcs". An unknown unit is kept as typed. */
export function normalizeUnit(unit: string | null | undefined): string {
  const typed = String(unit ?? '')
    .trim()
    .toLowerCase()
    .replace(/\.$/, '')
  return ALIASES[typed] ?? typed
}

/**
 * `quantity` of `fromUnit`, expressed in `toUnit` -- or null when one cannot
 * be turned into the other.
 *
 * Converts within mass (mg, g, kg, oz, lb), within volume (ml, l) and between
 * the names for a single piece (pcs, piece, item, each, tablet). A unit is
 * always convertible to itself, known or not ("tsp" to "tsp"). Mass to volume,
 * pieces to packs, or anything to a unit this does not know, is null: the
 * caller shows no estimate rather than a wrong one.
 */
export function convertUnits(
  quantity: number,
  fromUnit: string | null | undefined,
  toUnit: string | null | undefined
): number | null {
  const from = normalizeUnit(fromUnit)
  const to = normalizeUnit(toUnit)
  if (from === to) return quantity
  const a = UNITS[from]
  const b = UNITS[to]
  if (!a || !b || a.family !== b.family) return null
  return (quantity * a.factor) / b.factor
}

/** The fields of a supplier product the estimate reads. */
export interface PricedProduct {
  price?: number | null
  package_size?: string | null
  package_unit?: string | null
  package_size_value?: number | null
  price_per_unit?: number | null
}

/** "25kg", "1", "11,5 g" -> 25, 1, 11.5; null when there is no leading number. */
const leadingNumber = (text: string | null | undefined): number | null => {
  const match = String(text ?? '').match(/^\s*(\d+(?:[.,]\d+)?)/)
  if (!match) return null
  const n = Number(match[1].replace(',', '.'))
  return Number.isFinite(n) ? n : null
}

/**
 * The unit `package_size_value` -- and so the price per unit -- is counted in.
 *
 * Not simply `package_unit`. The scrapers store the size normalised to the
 * base unit: a 1 kg sack is `package_unit: "kg"`, `package_size_value: 1000`,
 * and its `price_per_unit` is per gram (the products page and the shopping
 * list read it that way too). Reading that price as "per kg" made a 5 kg
 * estimate come out a thousand times too small.
 *
 * A product added by URL is the exception: its size is stored as written
 * (1 kg -> `package_size_value: 1`). The two are told apart by comparing the
 * stored value with the number in `package_size`; when that cannot be done the
 * normalised form is assumed, as everywhere else in the app.
 */
function sizeValueUnit(product: PricedProduct): string | null {
  const unit = normalizeUnit(product.package_unit)
  if (!unit) return null
  const known = UNITS[unit]
  if (!known || known.factor === 1) return unit
  const written = leadingNumber(product.package_size)
  const stored = product.package_size_value
  if (written && stored && Math.abs(stored - written) <= written * 0.01) {
    return unit
  }
  return BASE_UNIT[known.family]
}

/**
 * The size of one package of `product` in `unit` -- 1000 for a 1 kg sack
 * asked in g, 1 asked in kg -- or null when the product stores no size, or
 * one that cannot be expressed in `unit` (#39).
 *
 * Reads `package_size_value` in the unit `sizeValueUnit` works out, so a
 * scraped row (1 kg stored as 1000 g) and a row added by URL (stored as 1 kg)
 * give the same answer. A row with no stored size falls back to the size as
 * written ("500g" with `package_unit: "g"`), as the backend's `pack_size_in`
 * (modules/wanted_item_cost.py) does (#589).
 */
export function packageSizeIn(product: PricedProduct, unit: string): number | null {
  const stored = product.package_size_value
  if (stored == null || !(Number(stored) > 0)) {
    const written = leadingNumber(product.package_size)
    if (!written) return null
    return convertUnits(written, normalizeUnit(product.package_unit), unit)
  }
  const storedUnit = sizeValueUnit(product)
  if (!storedUnit) return null
  return convertUnits(Number(stored), storedUnit, unit)
}

/** Units that count packs rather than measure an amount; no unit counts packs too. */
const PACK_COUNTS = new Set(['', 'pkg', 'pcs'])

/** True when `unit` counts packs (pkg, pcs, a piece, none) rather than measuring. */
export function countsPacks(unit: string | null | undefined): boolean {
  return PACK_COUNTS.has(normalizeUnit(unit))
}

/**
 * What `quantity` `unit` of `product` costs from its pack price -- the
 * shopping list's rule, and the same as the backend's `estimate_wanted_cost`
 * (modules/wanted_item_cost.py), so the list and the API agree (#589):
 *
 * - an amount by weight or volume costs its share of the pack price (5 kg of
 *   a 25 kg sack is a fifth of it, 300 g of a 100 g pack three packs);
 * - an amount in packs, pieces or no unit is that many packs;
 * - anything else -- no price, no pack size, grams of something sold by the
 *   litre, a unit nothing converts -- is null rather than a wrong number.
 *
 * Rounded to cents, as the backend rounds.
 */
export function estimateWantedCost(
  product: PricedProduct,
  quantity: number | string | null | undefined,
  unit: string | null | undefined
): number | null {
  if (product.price == null || quantity == null || quantity === '') return null
  const price = Number(product.price)
  const qty = Number(quantity)
  if (!Number.isFinite(price) || !Number.isFinite(qty)) return null
  if (countsPacks(unit)) return Math.round(price * qty * 100) / 100
  const size = packageSizeIn(product, normalizeUnit(unit))
  if (size == null || !(size > 0)) return null
  return Math.round(((price * qty) / size) * 100) / 100
}

/**
 * The product's price for one unit, and which unit that is.
 *
 * The stored `price_per_unit` when there is one, else the package price
 * divided by the package size. `value` is null when neither can be worked out;
 * `unit` is null when the product does not say what it is sold by.
 */
export function pricePerUnitOf(product: PricedProduct): {
  value: number | null
  unit: string | null
} {
  const unit = sizeValueUnit(product)
  if (product.price_per_unit != null) {
    return { value: Number(product.price_per_unit), unit }
  }
  if (
    product.price != null &&
    product.package_size_value != null &&
    product.package_size_value > 0
  ) {
    return {
      value: Number(product.price) / Number(product.package_size_value),
      unit,
    }
  }
  return { value: null, unit }
}

/**
 * The estimated cost of `quantity` `unit` of `product`, or null when the
 * product has no usable price or is sold in a unit the amount cannot be
 * converted to.
 */
export function estimateSupplierCost(
  product: PricedProduct,
  quantity: number,
  unit: string
): number | null {
  const { value: perUnit, unit: perUnitUnit } = pricePerUnitOf(product)
  if (perUnit == null) return null
  if (!perUnitUnit) return quantity * perUnit
  const converted = convertUnits(quantity, unit, perUnitUnit)
  if (converted == null) return null
  return converted * perUnit
}
