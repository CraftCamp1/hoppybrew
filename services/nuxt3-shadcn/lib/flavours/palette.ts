/**
 * The colours of the flavour wheel, one hue for each source.
 *
 * Checked, not picked by eye: in this order round the circle every pair of
 * neighbours can be told apart in both themes, also with red-green colour
 * blindness (OKLab difference of 8 or more), and by everybody else with ease
 * (15 or more). Colour is never the only sign: every segment has its name,
 * and a fault has its own mark.
 */
import { PALETTE, type PaletteColour } from '@/lib/palette'

interface Hue {
  light: string
  dark: string
}

const hue = (name: PaletteColour): Hue => ({ light: PALETTE.light[name], dark: PALETTE.dark[name] })

export const SOURCE_HUES: Readonly<Record<string, Hue>> = {
  malt: hue('malt'),
  'sugar-fruit': hue('extra'),
  hops: hue('hop'),
  yeast: hue('yeast'),
  faults: hue('bad'),
  water: hue('water'),
  'wood-alcohol': hue('stageBrewing'),
  mouthfeel: hue('stageConditioning'),
}

/** What the outer rings are mixed with: the card they lie on, light and dark. */
const SURFACE: Hue = hue('card')
/** The text inside a segment: near-black or white. */
export const INK = { dark: '#0b1118', light: '#ffffff' } as const

const channels = (hex: string) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16))

/** `share` of `hex`, the rest `other`. */
export function mix(hex: string, other: string, share: number): string {
  const b = channels(other)
  return `#${channels(hex)
    .map((value, i) => Math.round(value * share + b[i] * (1 - share)).toString(16).padStart(2, '0'))
    .join('')}`
}

/** WCAG relative luminance. */
function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((value) => {
    const c = value / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** WCAG contrast ratio of two colours. */
export function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m)
  return (x + 0.05) / (y + 0.05)
}

/** Near-black or white, whichever reads better on `fill`. */
export const inkOn = (fill: string): string => (contrast(fill, INK.dark) >= contrast(fill, INK.light) ? INK.dark : INK.light)

/** How much of the hue each ring has: the further out, the paler. */
const SHARE = { source: 1, group: 0.5, flavour: 0.26 } as const

/** A segment's fill. Groups next to each other differ by a step, so their borders show. */
export function segmentFill(sourceKey: string, ring: keyof typeof SHARE, groupIndex: number, isDark: boolean): string {
  const theme = isDark ? 'dark' : 'light'
  const base = SOURCE_HUES[sourceKey]?.[theme] ?? PALETTE[theme].neutral
  const step = ring !== 'source' && groupIndex % 2 === 1 ? 0.12 : 0
  return mix(base, SURFACE[theme], SHARE[ring] + step)
}

/**
 * The wheel with expected flavours lit (`FlavourWheel`, `expected`): the part
 * of a segment that is lit, and a segment that is not. One kind of ink reads
 * on both in each theme, because a name can lie over the edge between them.
 */
const LIT_SHARE = { light: 0.5, dark: 0.4 } as const
const FADED_SHARE = 0.1
export function litFill(sourceKey: string, isDark: boolean): string {
  const theme = isDark ? 'dark' : 'light'
  return mix(SOURCE_HUES[sourceKey]?.[theme] ?? PALETTE[theme].neutral, SURFACE[theme], LIT_SHARE[theme])
}
export function fadedFill(sourceKey: string, isDark: boolean): string {
  const theme = isDark ? 'dark' : 'light'
  return mix(SOURCE_HUES[sourceKey]?.[theme] ?? PALETTE[theme].neutral, SURFACE[theme], FADED_SHARE)
}
export const inkOverLit = (isDark: boolean): string => (isDark ? INK.light : INK.dark)
