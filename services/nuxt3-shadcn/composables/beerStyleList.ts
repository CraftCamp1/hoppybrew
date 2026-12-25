/**
 * The style list's pure parts (#66): the glass for a style, how ranges
 * and codes are shown, guideline-source lookups, filtering and sorting, the
 * CSV export rows and the CSV import parser, and the refresh run's summary.
 *
 * Extracted from pages/beer-styles/index.vue. Nothing here touches Vue or the
 * network.
 */
import { styleSourceAbbr, styleSourceColor, type StyleSourceLike } from '@/composables/styleSource'
import type { BeerStyle } from '~/types/beer-style'
import { parseCsv, toCsv } from '@/lib/csv'
import { plural } from '~/lib/plural'
import { isBeverageType } from '@/lib/beverageTypes'
import { formatShortDate, formatShortDateTime } from '~/lib/dates'
import { tx } from '@/lib/translate'

export type BeerStyleSortKey = 'name' | 'abv' | 'ibu' | 'color'
export type BeerStyleSortOrder = 'asc' | 'desc'

/** A guideline source as the list looks it up by id. */
export type StyleSourceRow = StyleSourceLike & { id?: number | null }

/** The fields of a style the list filters, sorts and exports; the server sends null for an empty one. */
export type BeerStyleListRow = { [K in keyof BeerStyle]?: BeerStyle[K] | null }

/** One style read from an imported CSV: the bulk-import fields, plus `source`. */
export type ParsedBeerStyle = Record<string, unknown>

export interface BeerStyleFilters {
  search: string
  source: number | string | 'all'
  category: string | 'all'
  sortBy: BeerStyleSortKey
  sortOrder: BeerStyleSortOrder
}

/** Glass type for a style, from its name and category. */
export const beerGlassType = (styleName: string, category?: string): string => {
  const name = styleName?.toLowerCase() || ''
  const cat = category?.toLowerCase() || ''

  // Wheat beers → Weizen glass
  if (name.includes('weizen') || name.includes('weissbier') || name.includes('witbier') ||
    name.includes('wheat') || name.includes('hefeweizen') || name.includes('dunkelweizen') ||
    name.includes('kristallweizen') || cat.includes('wheat')) {
    return 'weizen'
  }

  // Pilsners and light lagers → Pilsner glass
  if (name.includes('pilsner') || name.includes('pils') || name.includes('pilsen') ||
    name.includes('helles') || name.includes('light lager') || name.includes('pale lager') ||
    name.includes('bohemian') || (name.includes('czech') && (name.includes('lager') || name.includes('pils')))) {
    return 'pilsner'
  }

  // Belgian strong ales, Tripels, Quads → Goblet/Chalice
  if (name.includes('tripel') || name.includes('quadrupel') || name.includes('quad') ||
    name.includes('belgian strong') || name.includes('belgian dark') || name.includes('belgian golden') ||
    name.includes('dubbel') || name.includes('abbey') || name.includes('trappist') ||
    (cat.includes('belgian') && (name.includes('strong') || name.includes('ale')))) {
    return 'goblet'
  }

  // Belgian ales, Sours → Tulip
  if (name.includes('saison') || name.includes('farmhouse') || name.includes('biere de garde') ||
    name.includes('sour') || name.includes('lambic') || name.includes('gueuze') || name.includes('gose') ||
    name.includes('flanders') || name.includes('fruit beer') || name.includes('belgian pale') ||
    name.includes('belgian blonde') || name.includes('wild ale')) {
    return 'tulip'
  }

  // IPAs → IPA glass
  if (name.includes('ipa') || name.includes('india pale') || name.includes('american pale') ||
    name.includes('double ipa') || name.includes('imperial ipa') || name.includes('session ipa') ||
    name.includes('hazy') || name.includes('neipa') || name.includes('new england')) {
    return 'ipa'
  }

  // Stouts and Porters → Stout glass
  if (name.includes('stout') || name.includes('porter') || name.includes('schwarzbier') ||
    name.includes('black ale') || name.includes('dark ale') || name.includes('imperial stout')) {
    return 'stout'
  }

  // Barleywines, Imperial/High ABV → Snifter
  if (name.includes('barleywine') || name.includes('barley wine') || name.includes('old ale') ||
    name.includes('imperial') || name.includes('strong ale') || name.includes('eisbock') ||
    name.includes('doppelbock') || name.includes('wheatwine')) {
    return 'snifter'
  }

  // Kölsch, Altbier → Stange
  if (name.includes('kolsch') || name.includes('kölsch') || name.includes('altbier') ||
    (name.includes('alt') && cat.includes('german'))) {
    return 'stange'
  }

  // Scottish/Scotch ales → Tulip (closest to thistle)
  if (name.includes('scotch') || name.includes('scottish') || name.includes('wee heavy')) {
    return 'tulip'
  }

  // German lagers, Bocks, Märzen → Mug/Stein
  if (name.includes('bock') || name.includes('märzen') || name.includes('marzen') ||
    name.includes('oktoberfest') || name.includes('festbier') || name.includes('vienna') ||
    name.includes('dunkel') || name.includes('rauchbier') || name.includes('kellerbier') ||
    (cat.includes('german') && name.includes('lager'))) {
    return 'mug'
  }

  // British ales → Pint (nonic)
  if (name.includes('bitter') || name.includes('esb') || name.includes('mild') ||
    name.includes('brown ale') || name.includes('english') || name.includes('british') ||
    name.includes('nut brown') || name.includes('amber ale') || name.includes('red ale') ||
    cat.includes('english') || cat.includes('british')) {
    return 'pint'
  }

  // American ales → IPA glass (versatile)
  if (name.includes('american') || name.includes('cream ale') || name.includes('blonde ale') ||
    cat.includes('american')) {
    return 'ipa'
  }

  // Default to pint glass
  return 'pint'
}

/**
 * The style code to show. An older import wrote the string "None" into
 * style_code for every Brewers Association style. The refresh clears it; this
 * keeps it off the cards and the table in the meantime (#438).
 */
export const displayStyleCode = (
  style: { style_code?: string | null } | null | undefined
): string => {
  const code = (style?.style_code || '').trim()
  return code.toLowerCase() === 'none' ? '' : code
}

/** "4.5-6%", "20+", "0-40" or "N/A". */
/** Whether a style has a value for a range: a card leaves out one it has not (2.1.1). */
export const hasStyleRange = (
  min: number | null | undefined,
  max: number | null | undefined
): boolean => (min !== null && min !== undefined) || (max !== null && max !== undefined)

export const formatStyleRange = (
  min: number | null | undefined,
  max: number | null | undefined,
  suffix = ''
): string => {
  if (min === null || min === undefined) min = null
  if (max === null || max === undefined) max = null
  if (min === null && max === null) return 'N/A'
  if (min !== null && max !== null) return `${min}-${max}${suffix}`
  if (min !== null) return `${min}+${suffix}`
  if (max !== null) return `0-${max}${suffix}`
  return 'N/A'
}

/**
 * A gravity range with the three decimals a gravity is written with:
 * "1.050-1.060", not "1.05-1.06", and "1.000-1.020", not "1-1.02".
 */
export const formatStyleGravityRange = (
  min: number | null | undefined,
  max: number | null | undefined,
  dash = '-'
): string => {
  const low = min == null ? null : Number(min).toFixed(3)
  const high = max == null ? null : Number(max).toFixed(3)
  if (low !== null && high !== null) return `${low}${dash}${high}`
  if (low !== null) return `${low}+`
  return high !== null ? tx('up to {0}', [high]) : 'N/A'
}

/** What the page (and so the CSV export's Source column) says for a style with no source. */
export const UNKNOWN_STYLE_SOURCE = 'Unknown'

/** A guideline source's name by id. */
export const styleSourceNameFor = (sources: StyleSourceRow[], sourceId: number | null | undefined): string => {
  if (!sourceId) return UNKNOWN_STYLE_SOURCE
  const source = sources.find((s) => s.id === sourceId)
  return source?.name || source?.abbreviation || UNKNOWN_STYLE_SOURCE
}

/** A guideline source's abbreviation by id. */
export const styleSourceAbbrFor = (sources: StyleSourceRow[], sourceId: number | null | undefined): string => {
  if (!sourceId) return '?'
  return styleSourceAbbr(sources.find((s) => s.id === sourceId))
}

/** A source badge's colour, shared with the detail page so the two agree (#441). */
export const styleSourceColorFor = (sources: StyleSourceRow[], sourceId: number | null | undefined): string =>
  styleSourceColor(styleSourceAbbrFor(sources, sourceId))

/** The subcategories present, sorted. */
export function beerStyleCategories(styles: BeerStyleListRow[]): string[] {
  const cats = new Set<string>()
  styles.forEach((s) => {
    if (s.subcategory) cats.add(s.subcategory)
  })
  return Array.from(cats).sort()
}

/** Search, source and category filters, then the sort. */
export function filterBeerStyles<T extends BeerStyleListRow>(styles: T[], f: BeerStyleFilters): T[] {
  let filtered = [...styles]

  // Search filter
  if (f.search) {
    const q = f.search.toLowerCase()
    filtered = filtered.filter(
      (s) =>
        s.name?.toLowerCase().includes(q) ||
        s.style_code?.toLowerCase().includes(q) ||
        s.description?.toLowerCase().includes(q) ||
        s.subcategory?.toLowerCase().includes(q)
    )
  }

  // Source filter
  if (f.source !== 'all') {
    // Handle both number and string comparison (Select might convert to string)
    const sourceId = typeof f.source === 'string' ? parseInt(f.source) : f.source
    filtered = filtered.filter((s) => s.guideline_source_id === sourceId)
  }

  // Category filter
  if (f.category !== 'all') {
    filtered = filtered.filter((s) => s.subcategory === f.category)
  }

  // Sort
  const direction = f.sortOrder === 'asc' ? 1 : -1
  filtered.sort((a, b) => {
    if (f.sortBy === 'name') return direction * (a.name || '').localeCompare(b.name || '')
    return compareStyleFigure(styleSortFigure(a, f.sortBy), styleSortFigure(b, f.sortBy), direction)
  })

  return filtered
}

/** The figure a numeric sort reads: the low end of the style's range, or null. */
function styleSortFigure(style: BeerStyleListRow, key: Exclude<BeerStyleSortKey, 'name'>): number | null {
  if (key === 'abv') return style.abv_min ?? null
  if (key === 'ibu') return style.ibu_min ?? null
  return style.color_min_srm ?? style.color_min_ebc ?? null
}

/**
 * Two styles by one figure. A style that has no such figure goes after every
 * style that has, whichever way the list is sorted: a cider has no IBU and no
 * colour, which is not the same as an IBU of 0, and sorting it as 0 put every
 * cider at the top of the list. A figure of 0 is a figure.
 */
function compareStyleFigure(a: number | null, b: number | null, direction: number): number {
  if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
  return direction * (a - b)
}

const CSV_HEADERS = [
  'ID',
  'Name',
  'Style Code',
  'Source',
  'ABV Min',
  'ABV Max',
  'OG Min',
  'OG Max',
  'FG Min',
  'FG Max',
  'IBU Min',
  'IBU Max',
  'EBC Min',
  'EBC Max',
  'SRM Min',
  'SRM Max',
  'Description',
  // Added after the columns the export always had, so those keep their
  // places. The category heading and the drink: without them a cider style
  // imported into another install arrived as a beer style with no category.
  'Category',
  'Beverage',
  // Where the style is written down. For a style HoppyBrew holds only the
  // numbers of (the BJCP cider styles), this link is its description.
  'Source URL',
]

/**
 * The export CSV for these styles (header plus one row each), through
 * `toCsv` (#548): a missing value is an empty field and a 0 stays `0` (`x ||
 * ''` wrote 0 as nothing); a field with a comma, a quote or a line break is
 * quoted; the style code is the one the page shows, so an old import's "None"
 * is not exported as a code. The description is written whole: a re-import
 * writes it back, and a cut one would replace the full text.
 */
export function beerStylesCsv(styles: BeerStyleListRow[], sourceName: (id: number | null | undefined) => string): string {
  const rows = styles.map((s) => [
    s.id,
    s.name,
    displayStyleCode(s),
    sourceName(s.guideline_source_id),
    s.abv_min,
    s.abv_max,
    s.og_min,
    s.og_max,
    s.fg_min,
    s.fg_max,
    s.ibu_min,
    s.ibu_max,
    s.color_min_ebc,
    s.color_max_ebc,
    s.color_min_srm,
    s.color_max_srm,
    s.description,
    s.subcategory,
    s.beverage_type,
    s.source_url,
  ])
  return toCsv([CSV_HEADERS, ...rows])
}

const parsedNumber = (value: string | null, parse: (v: string) => number): number | null => {
  if (value === null) return null
  const n = parse(value)
  return Number.isFinite(n) ? n : null
}
const float = (value: string | null) => parsedNumber(value, parseFloat)
const text = (value: string | null) => value
// "cider", "Cider": a drink this build knows, else nothing (the server then
// goes by the category heading, as it does for a file without the column).
const beverage = (value: string | null) => {
  const key = (value || '').toLowerCase()
  return isBeverageType(key) ? key : null
}

/**
 * The import's columns: header (lower case, spaces as `_`, so the export's
 * "ABV Min" and the API's `abv_min` both match) -> the bulk-import field and
 * how to read the cell.
 */
const IMPORT_COLUMNS: Record<string, [string, (value: string | null) => unknown]> = {
  name: ['name', text],
  // The guideline source the style is filed under (#550): the export writes
  // it, and the import sends each source's rows to that source.
  source: ['source', text],
  // "None" is what an older import stored for a missing code (#438), and
  // what this page's export wrote for it until #548.
  style_code: ['style_code', (v) => (v && v.toLowerCase() !== 'none' ? v : null)],
  abv_min: ['abv_min', float],
  abv_max: ['abv_max', float],
  og_min: ['og_min', float],
  og_max: ['og_max', float],
  fg_min: ['fg_min', float],
  fg_max: ['fg_max', float],
  // Decimal since 0085_style_ibu_numeric (#550): parseInt read 7.5 as 7.
  ibu_min: ['ibu_min', float],
  ibu_max: ['ibu_max', float],
  ebc_min: ['ebc_min', float],
  ebc_max: ['ebc_max', float],
  color_min_ebc: ['ebc_min', float],
  color_max_ebc: ['ebc_max', float],
  srm_min: ['srm_min', float],
  srm_max: ['srm_max', float],
  color_min_srm: ['srm_min', float],
  color_max_srm: ['srm_max', float],
  description: ['description', text],
  // The export's "Category" is the style's subcategory heading.
  category: ['subcategory', text],
  subcategory: ['subcategory', text],
  beverage: ['beverage_type', beverage],
  beverage_type: ['beverage_type', beverage],
  source_url: ['url', text],
  url: ['url', text],
}

/**
 * The styles in an imported CSV, for the bulk-import endpoint. Throws with
 * the sentence the import dialog shows when the file has nothing usable.
 *
 * Read with `parseCsv` (#548): a quoted field keeps its commas, quotes and
 * line breaks, so the page re-imports its own export. It used to split on
 * every `,` and `\n`.
 */
export function parseBeerStylesCsv(csv: string): ParsedBeerStyle[] {
  const [header, ...records] = parseCsv(csv)
  if (!header || records.length === 0) {
    throw new Error(tx('CSV file must have at least a header and one data row'))
  }

  const columns = header.map((h) => IMPORT_COLUMNS[h.trim().toLowerCase().replace(/\s+/g, '_')])
  const styles: ParsedBeerStyle[] = []

  for (const values of records) {
    const style: ParsedBeerStyle = {}
    columns.forEach((column, index) => {
      if (!column) return
      const [field, read] = column
      style[field] = read(values[index]?.trim() || null)
    })

    if (style.name) {
      styles.push(style)
    }
  }

  if (styles.length === 0) {
    throw new Error(tx('No valid styles found in CSV'))
  }
  return styles
}

/** Where a CSV's rows go when the file does not say (a CSV written by hand). */
export const CSV_IMPORT_SOURCE = 'CSV Import'

/**
 * The bulk-import requests for parsed styles: one per guideline source, in
 * the order the sources first appear (#550).
 *
 * `POST /beer-styles/bulk-import` files every item under the request's
 * `source_name` and matches an existing style by source + name (case and
 * spacing ignored), updating it in place. The page sent every row as "CSV
 * Import" and dropped the Source column its own export writes, so importing
 * an export matched nothing and added a copy of every style. Now a row with a
 * Source goes to that source and updates the style it came from; a row
 * without one -- a file with no Source column, an empty cell, or the export's
 * "Unknown" for a style with no source -- still goes to "CSV Import".
 */
export function beerStyleImportRequests(
  styles: ParsedBeerStyle[]
): { source_name: string; styles: ParsedBeerStyle[] }[] {
  const bySource = new Map<string, ParsedBeerStyle[]>()
  for (const { source, ...style } of styles) {
    const named = typeof source === 'string' ? source.trim() : ''
    const sourceName = named && named !== UNKNOWN_STYLE_SOURCE ? named : CSV_IMPORT_SOURCE
    const group = bySource.get(sourceName) ?? []
    group.push(style)
    bySource.set(sourceName, group)
  }
  return [...bySource].map(([source_name, group]) => ({ source_name, styles: group }))
}

// ── Scraper refresh control plane (#46) ───────────────────────────────────────
export interface BeerStyleRefreshRun {
  id: number
  status: 'queued' | 'running' | 'success' | 'failed'
  started_at?: string | null
  finished_at?: string | null
  imported_count?: number | null
  updated_count?: number | null
  unchanged_count?: number | null
  total_count?: number | null
  error_message?: string | null
}

/**
 * What a refresh did. It mostly rewrites styles that already exist rather
 * than adding new ones, so "Imported 0 new" was the usual - and useless -
 * report (#438).
 */
export function beerStyleRefreshSummary(run: BeerStyleRefreshRun | null): string {
  if (!run) return ''
  const parts: string[] = []
  if (run.imported_count) parts.push(tx('{0} added', [run.imported_count]))
  if (run.updated_count) parts.push(tx('{0} updated', [run.updated_count]))
  if (run.unchanged_count) parts.push(tx('{0} already up to date', [run.unchanged_count]))
  if (parts.length === 0) parts.push(tx('nothing changed'))
  if (run.total_count != null) parts.push(tx('{0} in total', [plural(run.total_count, 'style')]))
  return parts.join(' · ')
}

/**
 * A failed run's error reads like the network library wrote it
 * ("HTTPSConnectionPool(host=...): Max retries exceeded ... NameResolutionError"):
 * the server could not reach the style pages at all.
 */
const OFFLINE_ERROR =
  /HTTPS?ConnectionPool|Max retries exceeded|NameResolution|Failed to resolve|Temporary failure in name resolution|Name or service not known|Network is unreachable|Connection refused|ConnectionError|timed out|getaddrinfo/i

/** The message for an offline server, in words a brewer can act on. */
export const BEER_STYLE_OFFLINE_MESSAGE =
  tx('HoppyBrew could not download the beer styles. The server needs internet access to reach worldbeercup.org; check its connection and try again.')

/**
 * What to tell the brewer when loading the styles failed, or null when the
 * last run did not fail. An offline server gets the friendly explanation; any
 * other failure keeps its own message after a plain first sentence.
 */
export function beerStyleLoadError(run: BeerStyleRefreshRun | null): string | null {
  if (!run || run.status !== 'failed') return null
  const detail = (run.error_message || '').trim()
  if (!detail) return tx('Loading the styles failed. Try again.')
  if (OFFLINE_ERROR.test(detail)) return BEER_STYLE_OFFLINE_MESSAGE
  return tx('Loading the styles failed: {0}', [detail])
}

/** "10 Dec, 09:05" (en-GB) for a refresh run's times; '' when missing. */
export function formatBeerStyleRefreshTime(ts?: string | null): string {
  return formatShortDateTime(ts, { empty: '' })
}

/**
 * The refresh status as one sentence (2.1.1): "Styles updated 15 Dec,
 * 168 styles". The line used to start with a bare lowercase "success" pill.
 */
export function beerStyleRefreshSentence(run: BeerStyleRefreshRun | null): string {
  if (!run) return ''
  if (run.status === 'success') {
    const when = formatShortDate(run.finished_at, { empty: '' })
    const total = run.total_count != null ? `, ${plural(run.total_count, 'style')}` : ''
    return `${when ? tx('Styles updated {0}', [when]) : tx('Styles updated')}${total}`
  }
  if (run.status === 'failed') {
    const when = formatBeerStyleRefreshTime(run.finished_at)
    return `${beerStyleLoadError(run)}${when ? ` (${when})` : ''}`
  }
  const started = formatBeerStyleRefreshTime(run.started_at)
  return started ? tx('Updating the styles, started {0}…', [started]) : tx('Updating the styles…')
}
