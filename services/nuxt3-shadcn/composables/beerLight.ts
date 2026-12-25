/**
 * The light of the beer (docs/colours.md): the head of a batch fades from the
 * colour of its beer to the colour of the stage it is in, and a recipe card
 * glows from below in the colour of its beer.
 *
 * Only on calm, large areas: never behind a chart, a table or a form. The
 * strength is a CSS variable (`--light-beer`, `--light-stage` in
 * assets/css/tailwind.css), which is 0 on paper and for a reader who asks for
 * more contrast.
 */
import { beerGlowColour } from '@/lib/beerColor'

type Srm = number | string | null | undefined

/** The CSS variable of each status; archived and unknown are neutral. */
const STAGE_VARIABLE: Record<string, string> = {
  planning: '--stage-planning',
  brewing: '--stage-brewing',
  fermenting: '--stage-fermenting',
  conditioning: '--stage-conditioning',
  packaging: '--stage-packaging',
  complete: '--stage-complete',
}

type Light = { backgroundImage: string; '--muted-foreground': string }

/** The quiet text is stronger where there is light behind it. */
const READABLE = { '--muted-foreground': 'var(--light-text)' }

const toNumber = (srm: Srm): number | null => {
  const value = typeof srm === 'string' ? parseFloat(srm) : srm
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

/** `#rrggbb` as `r g b`, for `rgb(r g b / alpha)`. */
const channels = (hex: string): string =>
  [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(' ')

const beer = (srm: Srm, strength = '1'): string =>
  `rgb(${channels(beerGlowColour(toNumber(srm)))} / calc(var(--light-beer) * ${strength}))`

/**
 * From the beer on the left to the stage on the right. Without a colour on
 * record (a cider, an old import) only the stage gives light.
 */
export function batchLight(srm: Srm, status?: string | null): Light {
  const stage = `hsl(var(${STAGE_VARIABLE[status ?? ''] ?? '--neutral'}) / var(--light-stage))`
  const from = toNumber(srm) ? beer(srm) : 'transparent'
  return { ...READABLE, backgroundImage: `linear-gradient(100deg, ${from}, transparent 52%, ${stage})` }
}

/** The glow under a glass on a recipe card; nothing without a colour. */
export function glassLight(srm: Srm): Light | undefined {
  if (!toNumber(srm)) return undefined
  return {
    ...READABLE,
    backgroundImage: `radial-gradient(ellipse 85% 75% at 50% 108%, ${beer(srm)}, ${beer(srm, '0.35')} 60%, transparent)`,
  }
}
