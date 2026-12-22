/**
 * Beer-style colour on the style list (#66): SRM to an on-screen colour, the
 * swatch gradients, and a style's colour range in the chosen unit.
 *
 * Extracted from pages/beer-styles/index.vue. EBC <-> SRM comes from
 * lib/colour.ts, the one place the browser converts colour scales (#427).
 * The page used to multiply by 0.508 one way and by 1.97 the other, which are
 * not each other's inverse.
 */
import { ebcToSrmOrNull as ebcToSrm, srmToEbcOrNull as srmToEbc } from '@/lib/colour'

// SRM to RGB color mapping for accurate beer colors
// Based on standard SRM color chart
export const SRM_COLOURS: Record<number, string> = {
  1: '#FFE699',
  2: '#FFD878',
  3: '#FFCA5A',
  4: '#FFBF42',
  5: '#FBB123',
  6: '#F8A600',
  7: '#F39C00',
  8: '#EA8F00',
  9: '#E58500',
  10: '#DE7C00',
  11: '#D77200',
  12: '#CF6900',
  13: '#CB6200',
  14: '#C35900',
  15: '#BB5100',
  16: '#B54C00',
  17: '#B04500',
  18: '#A63E00',
  19: '#A13700',
  20: '#9B3200',
  21: '#952D00',
  22: '#8E2900',
  23: '#882300',
  24: '#821E00',
  25: '#7B1A00',
  26: '#771900',
  27: '#701400',
  28: '#6A0E00',
  29: '#660D00',
  30: '#5E0B00',
  31: '#5A0A02',
  32: '#560A05',
  33: '#520907',
  34: '#4C0505',
  35: '#470606',
  36: '#440607',
  37: '#3F0708',
  38: '#3B0607',
  39: '#3A070B',
  40: '#36080A',
}

/** The colour for an SRM value, rounded and clamped to 1-40; grey when unknown. */
export const srmColour = (srm: number | null | undefined): string => {
  if (srm === null || srm === undefined) return '#888888'
  const clampedSrm = Math.max(1, Math.min(40, Math.round(srm)))
  return SRM_COLOURS[clampedSrm] || '#36080A'
}

/** The colour figures of a beer style (`BeerStyle`) these helpers read. */
export interface StyleColourFields {
  color_min_srm?: number | null
  color_max_srm?: number | null
  color_min_ebc?: number | null
  color_max_ebc?: number | null
}

/** A style's colour range in SRM, from its SRM figures or else its EBC ones. */
export function styleSrmBounds(style: StyleColourFields): { minSrm: number | null; maxSrm: number | null } {
  const minSrm = style.color_min_srm ?? (style.color_min_ebc ? ebcToSrm(style.color_min_ebc) : null)
  const maxSrm = style.color_max_srm ?? (style.color_max_ebc ? ebcToSrm(style.color_max_ebc) : null)
  return { minSrm, maxSrm }
}

/** The colour of the middle of a style's range (the glass fill). */
export const averageSrmColour = (style: StyleColourFields): string => {
  let { minSrm, maxSrm } = styleSrmBounds(style)
  if (minSrm === null && maxSrm === null) return '#888888'
  if (minSrm === null) minSrm = 1
  if (maxSrm === null) maxSrm = 40
  const avgSrm = Math.round((minSrm + maxSrm) / 2)
  return srmColour(avgSrm)
}

/** A style's colour range in the chosen unit, converting where only the other is known. */
export const styleColourInUnit = (style: StyleColourFields, unit: string): { min: number | null; max: number | null } => {
  if (unit === 'ebc') {
    // Prefer EBC, convert from SRM if needed
    const min = style.color_min_ebc ?? (style.color_min_srm ? srmToEbc(style.color_min_srm) : null)
    const max = style.color_max_ebc ?? (style.color_max_srm ? srmToEbc(style.color_max_srm) : null)
    return { min, max }
  }
  // Prefer SRM, convert from EBC if needed
  const { minSrm, maxSrm } = styleSrmBounds(style)
  return { min: minSrm, max: maxSrm }
}

/** "4-7 SRM", "10+ EBC", "0-14 SRM" or "N/A". */
export const formatStyleColourRange = (style: StyleColourFields, unit: string): string => {
  const { min, max } = styleColourInUnit(style, unit)
  if (min === null && max === null) return 'N/A'
  const label = unit.toUpperCase()
  if (min !== null && max !== null) {
    return `${min.toFixed(0)}-${max.toFixed(0)} ${label}`
  }
  if (min !== null) return `${min.toFixed(0)}+ ${label}`
  if (max !== null) return `0-${max.toFixed(0)} ${label}`
  return 'N/A'
}

/** The full SRM scale (1-40) as one gradient. */
export function fullSrmGradient(): string {
  const stops: string[] = []
  for (let srm = 1; srm <= 40; srm++) {
    const pct = ((srm - 1) / 39) * 100
    stops.push(`${SRM_COLOURS[srm]} ${pct.toFixed(1)}%`)
  }
  return `linear-gradient(to right, ${stops.join(', ')})`
}

/** Where a style's colour range sits on the full SRM scale, in percent. */
export const styleColourRangePosition = (style: StyleColourFields): { start: number; end: number } => {
  let { minSrm, maxSrm } = styleSrmBounds(style)
  if (minSrm === null && maxSrm === null) return { start: 0, end: 100 }
  if (minSrm === null) minSrm = 1
  if (maxSrm === null) maxSrm = 40
  // Convert SRM 1-40 to percentage 0-100
  const start = ((Math.max(1, Math.min(40, minSrm)) - 1) / 39) * 100
  const end = ((Math.max(1, Math.min(40, maxSrm)) - 1) / 39) * 100
  return { start, end }
}

/** SRM steps a range may span and still be one colour to a reader. */
const ONE_COLOUR_SPAN = 30

/**
 * The colour that stands for a style in a chart: the middle of its range, or
 * null when it has none. A range that runs over nearly the whole scale ("any
 * colour": a honey beer, an experimental IPA) has no middle worth showing,
 * where `averageSrmColour` would make it brown.
 */
export function styleChartColour(style: StyleColourFields): string | null {
  const { minSrm, maxSrm } = styleSrmBounds(style)
  if (minSrm === null && maxSrm === null) return null
  const span = Math.min(maxSrm ?? 40, 40) - Math.max(minSrm ?? 1, 1)
  return span > ONE_COLOUR_SPAN ? null : averageSrmColour(style)
}
