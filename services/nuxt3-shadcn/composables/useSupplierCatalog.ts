/**
 * The supplier catalogue the planning phase's order dialogs pick from: the
 * suppliers, their products, a ranked token search over them, and the
 * estimated cost of an order.
 *
 * Extracted from `BatchPlanningPhase.vue` (#66). The catalogue is loaded
 * lazily, the first time an order dialog opens. The search ranks its matches
 * and says why the first one is first (#39): the dialogs pre-select it. When
 * no product has every word of the recipe's name, it falls back to the
 * recipe's core name, so "Citra 2020" still finds "Citra pelety 2022- 100G".
 */
import { ref } from 'vue'
import { errorMessage } from '@/lib/errors'
import { convertUnits, estimateSupplierCost, normalizeUnit } from '@/composables/supplierCost'
import { normalizeBaseName, packageSizeOf } from '@/composables/packageSuggestion'
import { uiLocale, tx } from '@/lib/translate'

export type SupplierLite = {
  id: number
  name: string
  currency?: string
}

export type SupplierProductLite = {
  id: number
  supplier_id: number
  name: string
  manufacturer?: string | null
  category?: string | null
  price?: number | null
  currency?: string
  package_size?: string | null
  package_unit?: string | null
  package_size_value?: number | null
  price_per_unit?: number | null
  in_stock?: boolean | null
  product_data?: Record<string, unknown> | null
}

/** A supplier as `GET /api/suppliers` lists it, as far as the catalog reads it. */
interface SupplierRow {
  id: number | string
  name?: string | null
  currency?: string | null
}

/** A product as `GET /api/supplier-products` lists it, as far as the catalog reads it. */
interface SupplierProductRow {
  id: number | string
  supplier_id: number | string
  name?: string | null
  manufacturer?: string | null
  category?: string | null
  price?: number | string | null
  currency?: string | null
  package_size?: string | null
  package_unit?: string | null
  package_size_value?: number | string | null
  price_per_unit?: number | string | null
  in_stock?: boolean | null
  product_data?: Record<string, unknown> | null
}

/**
 * How a product matched a search, best first. `variety` and
 * `variety-other-year` are the tolerant matches: the core name matches once
 * harvest years, sizes, form words ("pelety", "slad") and asides in brackets
 * are left out; `variety-other-year` when the recipe names a harvest year and
 * the product names another one or none.
 */
export type MatchKind =
  | 'exact-name'
  | 'name'
  | 'alias'
  | 'manufacturer'
  | 'variety'
  | 'variety-other-year'

/** Why a product is where it is in the ranked matches. */
export interface MatchInfo {
  kind: MatchKind
  /** The alias that matched, for `alias`. */
  alias?: string
  /** For a tolerant match: the harvest year in the recipe's name and in the product's, null when not given. */
  recipeYear?: number | null
  productYear?: number | null
  inStock: boolean | null
  /** Price per base unit (g, ml or piece); null when unknown. */
  unitPrice: number | null
  unitPriceUnit: string | null
  /** One line for the dialog: "exact name match, in stock, €2.40/kg". */
  reason: string
}

/** A catalogue product with how it matched the search. */
export type SupplierMatch = SupplierProductLite & { match: MatchInfo }

/** An estimate as the order dialogs show it. */
export type EstimatedCost = { amount: number; currency: string }

function normalizeSupplierCategory(category?: string | null): string | null {
  if (!category) return null
  const c = category.toLowerCase().trim()
  if (['malt', 'malts', 'fermentable', 'fermentables', 'grain', 'grains'].includes(c)) return 'malt'
  if (['hop', 'hops'].includes(c)) return 'hop'
  if (['yeast', 'yeasts'].includes(c)) return 'yeast'
  if (['misc', 'miscs', 'adjunct', 'adjuncts', 'other'].includes(c)) return 'misc'
  return c || null
}

/**
 * A name as the search compares it: lower case, without diacritics
 * ("Mníchovský" -> "mnichovsky", "Žatecký" -> "zatecky"), trademark signs or
 * superscripts ("Výhodná Ponuka⁸"), with punctuation as spaces.
 */
export function foldName(value: string): string {
  return value
    .replace(/[\u2122\u00AE\u00A9\u00B2\u00B3\u00B9\u2070-\u209F]/g, ' ')
    .normalize('NFD')
    .replace(/\p{M}+/gu, '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
}

/** A name's words, without its package size ("Citra pelety 2022- 100G" -> citra, pelety, 2022). */
function wordsOf(name: string, packageSize?: string | null): string[] {
  const folded = foldName(normalizeBaseName(name, packageSize))
  return folded ? folded.split(' ') : []
}

function tokenizeSearch(value: string): string[] {
  return wordsOf(value).filter((t) => t.length >= 2)
}

const isNumber = (word: string) => /^\d+$/.test(word)

/**
 * A search word is in a name when it is part of one of the name's words
 * ("dextrin" in "Dextrínový", "lager" in "Saflager"), and a number only when
 * the name has that number ("50" is not in "500").
 */
function wordIn(token: string, words: readonly string[]): boolean {
  return isNumber(token) ? words.includes(token) : words.some((w) => w.includes(token))
}

// ---------------------------------------------------------------------------
// Tolerant matching (#39): the recipe says "Citra 2020", the supplier sells
// "Citra pelety 2022- 100G".
// ---------------------------------------------------------------------------

/** A harvest year in a name: 19xx or 20xx. */
const HARVEST_YEAR = /^(19|20)\d\d$/

/**
 * Words that say what form an ingredient is sold in, not which one it is.
 * Taken from the live catalogue and recipes (10 Dec 2026): hop products are
 * "CITRA Pelety" and "Simcoe pelety 2023 – 100G"; malts are "SLAD
 * MNÍCHOVSKÝ", "SLADY KARAMELOVÉ" and "Crisp Dextrin Malt"; recipes say
 * "Dextrin Malt" and "Oats Malted". "pellets", "t90" and "granule" are the
 * English and trade names for the same hop forms; none is on live yet.
 */
export const FORM_WORDS: ReadonlySet<string> = new Set([
  'pelety',
  'pellets',
  'pellet',
  't90',
  'granule',
  'slad',
  'slady',
  'malt',
  'malted',
])

/**
 * Words that describe many products, not one. A tolerant match needs at least
 * one word that is not one of these: "Pale Malt" must not find "SLAD CARAMEL
 * PALE". From the live recipe names: "Pale Ale", "Extra Pale", "Munich
 * Light", "Chocolate Dark", "Pale Crystal Malt", "Caramel 30", "Saflager Lager".
 */
export const GENERIC_WORDS: ReadonlySet<string> = new Set([
  'pale',
  'ale',
  'lager',
  'light',
  'dark',
  'extra',
  'crystal',
  'caramel',
])

/** A name's core words and harvest year: "Citra 2020" -> citra, 2020. */
interface CoreName {
  words: string[]
  year: number | null
}

/**
 * The core of a name: its words without the package size, harvest years, form
 * words and, for a recipe name, what it says in brackets ("Columbus/Tomahawk/
 * Zeus (CTZ)", "Pacific Hallertau (aka Pacifica)").
 */
function coreName(name: string, packageSize?: string | null, dropBrackets = false): CoreName {
  const text = dropBrackets ? name.replace(/\([^)]*\)/g, ' ') : name
  let year: number | null = null
  const words: string[] = []
  for (const word of wordsOf(text, packageSize)) {
    if (HARVEST_YEAR.test(word)) {
      year ??= Number(word)
    } else if (!FORM_WORDS.has(word) && (word.length >= 2 || isNumber(word))) {
      words.push(word)
    }
  }
  return { words, year }
}

/**
 * A multipack of several products, "Citra, Mosaic, Idaho 7 pelety 3 x 100g":
 * never a tolerant match for one of them.
 */
const MULTIPACK = /\d\s*x\s*\d/i

/** Enough to match on: one word that is neither generic nor a number. */
function isDistinctive(core: CoreName): boolean {
  return core.words.some((w) => !GENERIC_WORDS.has(w) && !isNumber(w))
}

/**
 * A recipe's core word is in a product's core words when it is one of them or
 * starts one ("dextrin", "Dextrínový"), is one of them plus an "s" ("Goldings",
 * "Oats"), or is two of them run together ("CaraBody" for "CARA BODY"). A
 * number must be one of them.
 */
function coreWordIn(word: string, words: readonly string[]): boolean {
  if (isNumber(word)) return words.includes(word)
  if (words.some((w) => w.startsWith(word))) return true
  if (word.length >= 4 && word.endsWith('s') && words.includes(word.slice(0, -1))) return true
  return words.some((w, i) => i + 1 < words.length && w + words[i + 1] === word)
}

function describeYear(recipeYear: number | null, productYear: number | null): string {
  if (recipeYear == null) return ''
  if (productYear == null) return tx(', harvest year not given (recipe says {0})', [recipeYear])
  if (productYear === recipeYear) return tx(', {0} harvest', [productYear])
  return tx(', {0} harvest (recipe says {1})', [productYear, recipeYear])
}

// The unit conversion and the price-per-unit rule live in
// composables/supplierCost.ts, where they are tested (#39).
export function estimateCost(product: SupplierProductLite, quantity: number, unit: string): number | null {
  return estimateSupplierCost(product, quantity, unit)
}

const BASE_UNITS = ['g', 'ml', 'pcs'] as const

/**
 * The product's price per gram, millilitre or piece, from its stored price
 * per unit, or its price over its package size (from the catalogue or, failing
 * that, its name). Null when neither is known.
 */
export function unitPriceOf(product: SupplierProductLite): { value: number; unit: string } | null {
  for (const base of BASE_UNITS) {
    const size = packageSizeOf(product, base)
    if (size && product.price != null) {
      return { value: Number(product.price) / size.size, unit: base }
    }
    const perOne = estimateSupplierCost(product, 1, base)
    if (perOne != null && product.package_unit && convertUnits(1, base, product.package_unit) != null) {
      return { value: perOne, unit: base }
    }
  }
  return null
}

/** "€2.40/kg" for a price per g, "€0.50/l" per ml, "€1.20/pcs" per piece. */
export function formatUnitPrice(value: number, unit: string, currency: string): string {
  const u = normalizeUnit(unit)
  if (u === 'g') return `${formatCurrency(value * 1000, currency)}/kg`
  if (u === 'ml') return `${formatCurrency(value * 1000, currency)}/l`
  return `${formatCurrency(value, currency)}/${unit}`
}

const KIND_ORDER: Record<MatchKind, number> = {
  'exact-name': 0,
  name: 1,
  alias: 2,
  manufacturer: 3,
  variety: 4,
  'variety-other-year': 5,
}

function describeMatch(
  kind: MatchKind,
  query: string,
  product: SupplierProductLite,
  alias: string | undefined,
  category: string,
  recipeYear: number | null,
  productYear: number | null
): string {
  if (kind === 'exact-name') return tx('exact name match')
  if (kind === 'name') return tx('name contains "{0}"', [query.trim()])
  if (kind === 'alias') return tx('matched on alias "{0}"', [alias])
  if (kind === 'manufacturer') return tx('matched with manufacturer "{0}"', [product.manufacturer || ''])
  const same = category === 'hop' ? tx('same variety') : tx('same core name')
  return `${same}${describeYear(recipeYear, productYear)}`
}

/**
 * The tolerant match of a recipe's core name with a product's name or one of
 * its aliases: every core word of the recipe's name is in it. Null when there
 * is none, or when the recipe's core is too generic to match on.
 */
function tolerantMatch(
  recipe: CoreName,
  product: SupplierProductLite,
  aliases: readonly string[]
): { kind: 'variety' | 'variety-other-year'; productYear: number | null } | null {
  if (!isDistinctive(recipe) || MULTIPACK.test(product.name)) return null
  for (const text of [product.name, ...aliases]) {
    const core = coreName(text, product.package_size)
    if (!recipe.words.every((w) => coreWordIn(w, core.words))) continue
    // A product that does not say its harvest year may be any year: it ranks
    // with the other years, so the one in stock at the lowest price comes first.
    const otherYear = recipe.year != null && core.year !== recipe.year
    return { kind: otherYear ? 'variety-other-year' : 'variety', productYear: core.year }
  }
  return null
}

/**
 * The catalogue products that match `query` in `desiredCategory`, best first.
 *
 * Names are compared without case, diacritics or package sizes, word by word
 * (see `wordIn`). A product matches when every word of the query is in its
 * name, manufacturer or aliases, or, failing that, when the query's core name
 * is in its name or an alias (see `tolerantMatch`: no harvest years, form
 * words or brackets). The order is: the name without its size is the query
 * (exact name), then every word is in the name, then every word is in one
 * alias, then the manufacturer supplied a word, then the core name matches
 * with the recipe's harvest year (or the recipe gives none), then with
 * another harvest year or none given;
 * within each, in stock first, then the lowest price per g/ml/piece, then the
 * catalogue's order. At most `limit` are returned.
 */
export function rankSupplierMatches(
  products: readonly SupplierProductLite[],
  query: string,
  desiredCategory: 'malt' | 'hop' | 'yeast' | 'misc',
  limit = 20
): SupplierMatch[] {
  const tokens = tokenizeSearch(query)
  const wanted = wordsOf(query).join(' ')
  const recipeCore = coreName(query, null, true)
  const ranked: (SupplierMatch & { position: number })[] = []

  products.forEach((p, position) => {
    const normalizedCategory = normalizeSupplierCategory(p.category)
    if (normalizedCategory && normalizedCategory !== desiredCategory) return

    const rawAliases = p.product_data?.aliases
    const aliases: string[] = Array.isArray(rawAliases)
      ? rawAliases.map((a: unknown) => String(a))
      : []
    const nameWords = wordsOf(p.name, p.package_size)
    const haystack = [...nameWords, ...wordsOf(p.manufacturer || ''), ...aliases.flatMap((a) => wordsOf(a))]

    let kind: MatchKind
    let alias: string | undefined
    let productYear: number | null = null
    if (tokens.every((t) => wordIn(t, haystack))) {
      alias = aliases.find((a) => {
        const words = wordsOf(a)
        return words.join(' ') === wanted || tokens.every((t) => wordIn(t, words))
      })
      kind =
        wanted && (nameWords.join(' ') === wanted || foldName(p.name) === wanted)
          ? 'exact-name'
          : tokens.every((t) => wordIn(t, nameWords))
            ? 'name'
            : alias !== undefined
              ? 'alias'
              : 'manufacturer'
    } else {
      const loose = tolerantMatch(recipeCore, p, aliases)
      if (!loose) return
      kind = loose.kind
      productYear = loose.productYear
    }

    const tolerant = kind === 'variety' || kind === 'variety-other-year'
    const inStock = p.in_stock == null ? null : Boolean(p.in_stock)
    const unitPrice = unitPriceOf(p)
    const parts = [describeMatch(kind, query, p, alias, desiredCategory, recipeCore.year, productYear)]
    if (inStock !== null) parts.push(inStock ? tx('in stock') : tx('out of stock'))
    if (unitPrice) parts.push(formatUnitPrice(unitPrice.value, unitPrice.unit, p.currency || 'EUR'))
    else parts.push(tx('no unit price'))

    ranked.push({
      ...p,
      position,
      match: {
        kind,
        alias,
        ...(tolerant ? { recipeYear: recipeCore.year, productYear } : {}),
        inStock,
        unitPrice: unitPrice?.value ?? null,
        unitPriceUnit: unitPrice?.unit ?? null,
        reason: parts.join(', '),
      },
    })
  })

  const stockOrder = (m: MatchInfo) => (m.inStock === true ? 0 : m.inStock === null ? 1 : 2)
  ranked.sort((a, b) => {
    const byKind = KIND_ORDER[a.match.kind] - KIND_ORDER[b.match.kind]
    if (byKind) return byKind
    const byStock = stockOrder(a.match) - stockOrder(b.match)
    if (byStock) return byStock
    const pa = a.match.unitPrice
    const pb = b.match.unitPrice
    if (pa != null && pb != null && pa !== pb) return pa - pb
    if ((pa == null) !== (pb == null)) return pa == null ? 1 : -1
    return a.position - b.position
  })

  return ranked.slice(0, limit).map(({ position: _position, ...match }) => match)
}

export function formatCurrency(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(uiLocale('en-US'), { style: 'currency', currency }).format(amount)
  } catch {
    return `${amount.toFixed(2)} ${currency}`
  }
}

export function useSupplierCatalog(buildUrl: (path: string) => string) {
  const supplierCatalogLoading = ref(false)
  const supplierCatalogError = ref<string | null>(null)
  const supplierCatalogSuppliers = ref<SupplierLite[]>([])
  const supplierCatalogProducts = ref<SupplierProductLite[]>([])

  function getSupplierNameById(id: number): string {
    return supplierCatalogSuppliers.value.find((s) => s.id === id)?.name || tx('Supplier {0}', [id])
  }

  async function ensureSupplierCatalogLoaded() {
    if (supplierCatalogLoading.value) return
    if (supplierCatalogProducts.value.length > 0 && supplierCatalogSuppliers.value.length > 0) return
    supplierCatalogLoading.value = true
    supplierCatalogError.value = null
    try {
      const [suppliersRes, productsRes] = await Promise.all([
        fetch(buildUrl('/api/suppliers')),
        fetch(buildUrl('/api/supplier-products?limit=1000')),
      ])
      if (suppliersRes.ok) {
        const data: { suppliers?: SupplierRow[] | null } | null = await suppliersRes.json()
        supplierCatalogSuppliers.value = (data?.suppliers || []).map((s) => ({
          id: Number(s.id),
          name: String(s.name || tx('Supplier {0}', [s.id])),
          currency: s.currency ? String(s.currency) : undefined,
        }))
      }
      if (productsRes.ok) {
        const data: { products?: SupplierProductRow[] | null } | null = await productsRes.json()
        supplierCatalogProducts.value = (data?.products || []).map((p) => ({
          id: Number(p.id),
          supplier_id: Number(p.supplier_id),
          name: String(p.name || ''),
          manufacturer: p.manufacturer ?? null,
          category: p.category ?? null,
          price: p.price != null ? Number(p.price) : null,
          currency: p.currency ? String(p.currency) : undefined,
          package_size: p.package_size ?? null,
          package_unit: p.package_unit ?? null,
          package_size_value: p.package_size_value != null ? Number(p.package_size_value) : null,
          price_per_unit: p.price_per_unit != null ? Number(p.price_per_unit) : null,
          in_stock: p.in_stock != null ? Boolean(p.in_stock) : null,
          product_data: p.product_data ?? null,
        }))
      }
    } catch (e) {
      supplierCatalogError.value = errorMessage(e, tx('Failed to load supplier catalog'))
    } finally {
      supplierCatalogLoading.value = false
    }
  }

  /** The ranked matches for `query`; see `rankSupplierMatches`. */
  function searchSupplierProducts(
    query: string,
    desiredCategory: 'malt' | 'hop' | 'yeast' | 'misc'
  ): SupplierMatch[] {
    return rankSupplierMatches(supplierCatalogProducts.value, query, desiredCategory)
  }

  return {
    supplierCatalogLoading,
    supplierCatalogError,
    supplierCatalogProducts,
    getSupplierNameById,
    ensureSupplierCatalogLoaded,
    searchSupplierProducts,
  }
}
