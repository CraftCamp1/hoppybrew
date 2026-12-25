/**
 * The colour of beer: the one table from SRM to a colour on screen.
 *
 * The glass, the style list, the colour calculator, the malt swatches and the
 * light on a batch (composables/beerLight.ts) all read it, so one beer has one
 * colour everywhere. There used to be three tables and two malt scales, and a
 * 4 SRM pilsner was lemon in the glass and gold on the Styles page.
 *
 * The common published SRM chart, straw to black. A screen colour for a beer
 * is always an approximation: the glass, the light and the depth change it.
 */
import { ebcToSrmOrNull } from '@/lib/colour'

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

/** The swatch when nobody recorded a colour: no beer looks like this. */
export const NO_COLOUR = '#8d8577'

/** What a glass without a colour on record is filled with: a pale beer. */
const PALE_SRM = 6

const clampSrm = (srm: number): number => Math.max(1, Math.min(40, Math.round(srm)))

/** The colour for an SRM value, rounded and clamped to 1-40; `NO_COLOUR` when unknown. */
export const srmColour = (srm: number | null | undefined): string => {
  if (srm === null || srm === undefined || Number.isNaN(srm)) return NO_COLOUR
  return SRM_COLOURS[clampSrm(srm)]
}

/**
 * The colour of the beer in a glass, from SRM. Anything above 40 is capped; a
 * beer without a colour gets a neutral pale one.
 */
export function getBeerHexFromColor(value?: number | null): string {
  if (!value || Number.isNaN(value)) return SRM_COLOURS[PALE_SRM]
  return SRM_COLOURS[clampSrm(value)]
}

/** The swatch of a malt or an adjunct, from its EBC; null when unknown. */
export function maltSwatch(ebc: number | null | undefined): string | null {
  if (!ebc) return null
  const srm = ebcToSrmOrNull(ebc)
  return srm === null ? null : srmColour(srm)
}

/** The darkest beer that still gives light: beyond it a stout is near black. */
const LIGHT_SRM_LIMIT = 20

/**
 * The colour a beer throws on the page around it: its own, up to amber-red. A
 * stout held to a lamp shines garnet, and near-black would be no light at all.
 */
export function beerGlowColour(srm?: number | null): string {
  if (!srm || Number.isNaN(srm)) return SRM_COLOURS[PALE_SRM]
  return SRM_COLOURS[clampSrm(Math.min(srm, LIGHT_SRM_LIMIT))]
}
