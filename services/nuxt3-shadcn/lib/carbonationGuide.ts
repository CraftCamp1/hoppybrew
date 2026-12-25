/**
 * The carbonation guide on the conditioning page: what to aim for, what to
 * hold the kegs at, and what to set the regulator to.
 *
 * Pure helpers, kept in `lib/` so Nuxt does not auto-import their names
 * app-wide. The pressure itself is never worked out here: it comes from
 * `POST /calculators/carbonation` (`useCarbonationPressure`), which is the
 * same equilibrium formula the packaging sheet inverts for its "That gives you
 * N volumes" line (`modules/brewing_calculations.py`), so the two cannot
 * disagree.
 *
 * What this file decides:
 *
 *  - **A target when the batch has none.** `target_co2_volumes` wins when it is
 *    recorded. Otherwise the recipe's style name is matched against a small
 *    table of style families (below) and the family's usual level is offered,
 *    with its range. A style that matches no family, or no style at all, gets
 *    2.4 volumes, a middle-of-the-road level for most beers.
 *  - **A keg temperature when the batch has none.** `carb_temp_c`, then
 *    `conditioning_temp_c`, then 3 °C (a typical keg fridge or chest freezer
 *    setting).
 *  - **How long it takes.** Set-and-forget carbonation of a full corny keg
 *    (about 19 L) already at keg temperature, at the equilibrium pressure, is
 *    usually ready in about 7 to 10 days. Shaking or a higher burst pressure is
 *    faster; the guide does not describe those, because a burst left on too
 *    long over-carbonates.
 */
import type { Batch } from '@/composables/useBatches'
import { isWortBased } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

/** A family of beer styles with the carbonation range brewers usually use. */
export interface StyleCo2Family {
  key: string
  label: string
  /** Volumes of CO2, lowest and highest usual. */
  min: number
  max: number
  /** What the guide offers when the batch has no target of its own. */
  typical: number
  /** Matched against the style name, lower-cased and without accents. */
  patterns: RegExp[]
}

/**
 * Style families, **in match order**: the first family with a matching
 * pattern wins. The order is what keeps the overlaps straight -- a
 * "Dunkelweizen" is a wheat beer and not a dunkel lager, an "English IPA" is
 * British and a "Belgian IPA" Belgian, so the American family, whose
 * patterns are the broadest, comes last.
 *
 * The ranges are the usual serving carbonation for each family, as homebrewing
 * references give them (British cask-style ales low, German wheat beers and
 * Belgian ales high). They are a starting point; the brewer's own number is
 * saved on the batch and wins.
 */
export const STYLE_CO2_FAMILIES: StyleCo2Family[] = [
  {
    key: 'wheat',
    label: tx('Wheat beers'),
    min: 3.0,
    max: 4.0,
    typical: 3.5,
    // "American Wheat" is left to the American family below.
    patterns: [/weiz/, /weiss/, /\bhefe/, /(?<!american )wheat/, /\bberliner\b/],
  },
  {
    key: 'belgian',
    label: tx('Belgian ales'),
    min: 2.5,
    max: 3.5,
    typical: 3.0,
    patterns: [
      /belgi/,
      /saison/,
      /\bwit(bier)?\b/,
      /tripel/,
      /dubbel/,
      /quad/,
      /trappist/,
      /abbey/,
      /biere de garde/,
      /lambic/,
      /g(u)?euze/,
      /flanders/,
      /farmhouse/,
    ],
  },
  {
    key: 'stout',
    label: tx('Stouts and porters'),
    min: 1.8,
    max: 2.3,
    typical: 2.1,
    patterns: [/stout/, /porter/],
  },
  {
    key: 'british',
    label: tx('British and Irish ales'),
    min: 1.8,
    max: 2.2,
    typical: 2.0,
    patterns: [
      /english/,
      /british/,
      /irish/,
      /scottish/,
      /scotch/,
      /\bbitter\b/,
      /\besb\b/,
      /\bmild\b/,
      /old ale/,
      /wee heavy/,
    ],
  },
  {
    key: 'lager',
    label: tx('Lagers, pilsners and German ales'),
    min: 2.4,
    max: 2.7,
    typical: 2.5,
    patterns: [
      /lager/,
      /pils/,
      /helles/,
      /marzen/,
      /oktoberfest/,
      /festbier/,
      /bock/,
      /dunkel/,
      /schwarz/,
      /vienna/,
      /kolsch/,
      /altbier/,
      /rauchbier/,
      /dortmund/,
      /keller/,
    ],
  },
  {
    key: 'american',
    label: tx('American ales and IPAs'),
    min: 2.3,
    max: 2.7,
    typical: 2.5,
    patterns: [
      /american/,
      /\bipa\b/,
      /india pale/,
      /\bapa\b/,
      /pale ale/,
      /new england/,
      /\bneipa\b/,
      /hazy/,
      /west coast/,
      /amber/,
      /cream ale/,
      /blonde/,
      /california common/,
      /red ale/,
      /brown ale/,
    ],
  },
]

/** Volumes offered when nothing else says what to aim for. */
export const FALLBACK_CO2_VOLUMES = 2.4
/** The range shown with the fallback: what most beers are served at. */
export const FALLBACK_CO2_RANGE = { min: 2.2, max: 2.7 }
/** °C, when the batch records no keg or conditioning temperature. */
export const DEFAULT_KEG_TEMP_C = 3
/** Days to carbonate at the equilibrium pressure (see the file comment). */
export const CARBONATION_DAYS = { min: 7, max: 10 }

/** Lower case, accents dropped: "Märzen" -> "marzen", "Kölsch" -> "kolsch". */
const normalise = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/ß/g, 'ss')
    .toLowerCase()

/** The family a style name belongs to, or null when none matches. */
export function styleCo2Family(styleName: string | null | undefined): StyleCo2Family | null {
  if (!styleName) return null
  const name = normalise(styleName)
  return STYLE_CO2_FAMILIES.find((family) => family.patterns.some((p) => p.test(name))) ?? null
}

export type TargetSource = 'batch' | 'style' | 'default'

export interface TargetSuggestion {
  volumes: number
  source: TargetSource
  /** The style family's range, or the general one. */
  range: { min: number; max: number }
  family: StyleCo2Family | null
}

const finite = (value: unknown): number | null => {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * What to aim for: the batch's own target, the style's usual level, or 2.4.
 *
 * The style families are beer's. A drink not made from wort (a cider) has
 * none, whatever its style is called: "English Cider" is not an English ale.
 */
export function suggestedTarget(
  batch: Pick<Batch, 'target_co2_volumes' | 'recipe' | 'beverage_type'> | null | undefined
): TargetSuggestion {
  const family = isWortBased(batch?.beverage_type)
    ? styleCo2Family(batch?.recipe?.style_name)
    : null
  const range = family ? { min: family.min, max: family.max } : { ...FALLBACK_CO2_RANGE }
  const recorded = finite(batch?.target_co2_volumes)
  if (recorded !== null && recorded > 0) {
    return { volumes: recorded, source: 'batch', range, family }
  }
  if (family) return { volumes: family.typical, source: 'style', range, family }
  return { volumes: FALLBACK_CO2_VOLUMES, source: 'default', range, family: null }
}

export type KegTempSource = 'carb' | 'conditioning' | 'default'

/**
 * The keg temperature: the conditioning one, the packaging record's, or 3 °C.
 *
 * One temperature for a kegged beer (2.3.0): the keg is held at the
 * conditioning temperature, so that comes first. The packaging record's
 * `carb_temp_c` is kept in step with it by the server, and is read here only
 * for a batch recorded before that.
 */
export function suggestedKegTemp(
  batch: Pick<Batch, 'carb_temp_c' | 'conditioning_temp_c'> | null | undefined
): { tempC: number; source: KegTempSource } {
  const conditioning = finite(batch?.conditioning_temp_c)
  if (conditioning !== null) return { tempC: conditioning, source: 'conditioning' }
  const carb = finite(batch?.carb_temp_c)
  if (carb !== null) return { tempC: carb, source: 'carb' }
  return { tempC: DEFAULT_KEG_TEMP_C, source: 'default' }
}

/** "2.5", "2": at most one decimal, no trailing zero. */
export const formatVolumes = (volumes: number) => String(Math.round(volumes * 10) / 10)

/**
 * A stored Celsius value as the brewer reads it: "3 °C", or with Fahrenheit
 * preferred "37.4 °F (3 °C)" -- the stored unit stays visible, because every
 * temperature box in the app takes Celsius.
 */
export function formatKegTemp(celsius: number, unit: 'celsius' | 'fahrenheit' = 'celsius'): string {
  const c = `${Math.round(celsius * 10) / 10} °C`
  if (unit !== 'fahrenheit') return c
  const f = Math.round(((celsius * 9) / 5 + 32) * 10) / 10
  return `${f} °F (${c})`
}

/** The kegs need this pressure, or none at all (`psi` at or below zero). */
export function guideSentence(
  pressureText: string | null,
  psi: number | null,
  tempText: string,
  /** What is in the keg, inside the sentence: "beer", "cider". */
  noun = 'beer'
): string | null {
  if (psi === null || pressureText === null) return null
  if (psi <= 0) {
    return (
      tx('At {0} the {1} already holds that much CO2 without any pressure. Pick a colder temperature or a higher target.', [tempText, noun])
    )
  }
  return (
    tx('Set the regulator to {0} and keep the kegs at {1}; at that setting it takes about {2}–{3} days to carbonate.', [pressureText, tempText, CARBONATION_DAYS.min, CARBONATION_DAYS.max])
  )
}

/**
 * Whether the guide applies: a batch that is conditioning, or packaged and
 * not finished, unless it was bottled or carbonated some other way (primed,
 * or packaged still). A batch with no packaging record yet gets it: kegging is
 * what the guide is for, and nothing says otherwise.
 */
export function showsCarbonationGuide(
  batch: Pick<Batch, 'status' | 'package_type' | 'carbonation_method'> | null | undefined
): boolean {
  if (!batch) return false
  if (batch.status !== 'conditioning' && batch.status !== 'packaging') return false
  if (batch.package_type === 'bottles') return false
  if (batch.carbonation_method === 'priming' || batch.carbonation_method === 'none') return false
  return true
}
