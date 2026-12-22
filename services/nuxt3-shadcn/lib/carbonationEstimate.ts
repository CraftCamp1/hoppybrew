/**
 * The carbonation estimate in words: what the conditioning page's header
 * says next to its keg glyph, and what the glyph's popover explains.
 *
 * The numbers come from `GET /batches/{id}/conditioning/carbonation`
 * (`modules/carbonation_estimate.py` has the model). Nothing measures the CO2
 * in a keg, so every sentence made here marks its figure as an estimate: "≈"
 * before an amount, "~" before a date.
 */
import type {
  CarbonationEstimate,
  CarbonationKeg,
} from '@/composables/fermentationSeries/conditioning'
import { formatVolumes } from '@/lib/carbonationGuide'

/** How the caller writes a date, a temperature and a pressure. */
export interface EstimateFormat {
  /** An ISO timestamp as a short date ("29 Dec"). */
  date: (iso: string) => string
  /** Degrees Celsius in the brewer's unit ("3 °C"). */
  temperature: (celsius: number) => string
  /** psi in the brewer's units ("11 psi (0.76 bar)"); null for no pressure. */
  pressure: (psi: number) => string | null
}

/** Two decimals: an estimate that moves a tenth a day needs the second. */
const vol = (volumes: number) => (Math.round(volumes * 100) / 100).toFixed(2).replace(/0$/, '')

/** How full the glyph is drawn: the estimate as a share of the target, 0 to 1. */
export function carbonationFill(estimate: CarbonationEstimate | null | undefined): number {
  const current = estimate?.current_volumes
  const target = estimate?.target?.volumes
  if (!estimate?.available || current == null || !target || target <= 0) return 0
  return Math.max(0, Math.min(1, current / target))
}

/** "at 0.76 bar (11 psi) and 3 °C", or only the temperature for bottles. */
function conditionsText(estimate: CarbonationEstimate, format: EstimateFormat): string {
  const conditions = estimate.conditions
  if (!conditions) return ''
  const temperature = format.temperature(conditions.temperature_c)
  const pressure =
    estimate.method === 'keg' && conditions.pressure_psi != null
      ? format.pressure(conditions.pressure_psi)
      : null
  return pressure ? `at ${pressure} and ${temperature}` : `at ${temperature}`
}

export interface CarbonationHeadline {
  /** "≈ 1.6 of 2.5 vol" */
  amount: string
  /** "64 %" */
  percent: string | null
  /** "ready ~29 Dec", or why there is no date. */
  outlook: string
  /** `warn` when the conditions will not get the beer to its target. */
  tone: 'progress' | 'ready' | 'warn'
}

/** The header's line beside the glyph; null when there is no estimate. */
export function carbonationHeadline(
  estimate: CarbonationEstimate | null | undefined,
  format: EstimateFormat
): CarbonationHeadline | null {
  if (!estimate?.available || estimate.current_volumes == null || !estimate.target) return null
  const target = estimate.target.volumes
  const amount = `≈ ${vol(estimate.current_volumes)} of ${formatVolumes(target)} vol`
  const percent = estimate.percent == null ? null : `${Math.round(estimate.percent)} %`
  const settles = estimate.settles_at_volumes
  const where = conditionsText(estimate, format)
  switch (estimate.outcome) {
    case 'ready':
      return {
        amount,
        percent,
        outlook: estimate.ready_at
          ? `carbonated since ~${format.date(estimate.ready_at)}`
          : 'carbonated',
        tone: 'ready',
      }
    case 'short':
      return {
        amount,
        percent,
        outlook:
          settles == null
            ? 'will not reach the target as it is kept now'
            : `${where} it settles at ${vol(settles)} vol, short of the target`,
        tone: 'warn',
      }
    case 'over':
      return {
        amount,
        percent,
        outlook:
          settles == null
            ? 'heading above the target'
            : `${where} it settles at ${vol(settles)} vol, above the target`,
        tone: 'warn',
      }
    case 'too_cold':
      return {
        amount,
        percent,
        outlook: `${where} the bottles are too cold to carbonate`,
        tone: 'warn',
      }
    default:
      return {
        amount,
        percent,
        outlook: estimate.ready_at ? `ready ~${format.date(estimate.ready_at)}` : 'carbonating',
        tone: 'progress',
      }
  }
}

// ---------------------------------------------------------------------------
// The kegs, one by one
// ---------------------------------------------------------------------------

const litres = (value: number) => `${Math.round(value * 100) / 100} L`

/**
 * What a set of kegs holds, in the order given: "2 × 19 L" for two alike,
 * "19 L + 9.5 L" for two that differ.
 */
export function kegLitresText(kegs: Pick<CarbonationKeg, 'volume_l'>[]): string {
  const counts = new Map<string, number>()
  for (const keg of kegs) {
    const text = litres(keg.volume_l)
    counts.set(text, (counts.get(text) ?? 0) + 1)
  }
  return [...counts].map(([text, count]) => (count > 1 ? `${count} × ${text}` : text)).join(' + ')
}

/** The estimate as one keg has it: its own amount, outcome and ready date. */
export function carbonationForKeg(
  estimate: CarbonationEstimate,
  keg: CarbonationKeg
): CarbonationEstimate {
  return {
    ...estimate,
    current_volumes: keg.current_volumes,
    percent: keg.percent,
    outcome: keg.outcome,
    ready_at: keg.ready_at,
    time_constant_days: keg.time_constant_days,
  }
}

/** Kegs that are equally full: one curve, so one line of figures. */
export interface CarbonationKegGroup {
  /** Index into the estimate's `curves`. */
  curve: number
  kegs: CarbonationKeg[]
  /** "2 × 19 L" */
  litres: string
  /** How full their glyphs are drawn, 0 to 1. */
  fill: number
  /** "≈ 1.6 vol": the target is said once, after the groups. */
  amount: string
  headline: CarbonationHeadline
}

/**
 * The kegs of the estimate by fill level, in the order the packaging record
 * lists them. Empty when the record does not list its kegs: the header then
 * draws the one glyph it always did.
 */
export function carbonationKegGroups(
  estimate: CarbonationEstimate | null | undefined,
  format: EstimateFormat
): CarbonationKegGroup[] {
  if (!estimate?.available || !estimate.kegs?.length) return []
  const byCurve = new Map<number, CarbonationKeg[]>()
  for (const keg of estimate.kegs) {
    byCurve.set(keg.curve, [...(byCurve.get(keg.curve) ?? []), keg])
  }
  const groups: CarbonationKegGroup[] = []
  for (const [curve, kegs] of byCurve) {
    const own = carbonationForKeg(estimate, kegs[0]!)
    const headline = carbonationHeadline(own, format)
    if (!headline) continue
    groups.push({
      curve,
      kegs,
      litres: kegLitresText(kegs),
      fill: carbonationFill(own),
      amount: `≈ ${vol(kegs[0]!.current_volumes)} vol`,
      headline,
    })
  }
  return groups
}

/**
 * What the groups' outlooks have in common, or null when they differ. Kegs
 * on one regulator settle at the same carbonation, so "settles short of the
 * target" is said once; ready dates differ, so each group says its own.
 */
export function sharedKegOutlook(groups: CarbonationKegGroup[]): string | null {
  const first = groups[0]?.headline.outlook
  if (first == null || groups.length < 2) return null
  return groups.every((group) => group.headline.outlook === first) ? first : null
}

const START_TEMPERATURE: Record<string, string> = {
  readings: 'the warmest fermentation reading of its last days',
  plan: "the fermentation plan's warmest step",
  bottling: 'the temperature at bottling',
  default: 'an assumed 20 °C',
}
const START_PRESSURE: Record<string, string> = {
  reading: 'the fermenter gauge read then',
  plan: "the plan's pressure for that step",
  none: 'no pressure on the fermenter',
}

/** The popover's sentences: what the estimate is made from. */
export function carbonationBasis(
  estimate: CarbonationEstimate | null | undefined,
  format: EstimateFormat,
  /** What is conditioning, inside the sentences: "beer", "cider". */
  noun = 'beer'
): string[] {
  if (!estimate?.available || !estimate.start || !estimate.target) return []
  const lines: string[] = []
  const start = estimate.start
  if (start.source === 'override') {
    lines.push(`Starts from ${vol(start.volumes)} vol at packaging, as entered in Setup.`)
  } else {
    const pressure =
      start.pressure_source === 'none'
        ? START_PRESSURE.none
        : `${format.pressure(start.pressure_psi) ?? ''} (${START_PRESSURE[start.pressure_source]})`
    lines.push(
      `Starts from ${vol(start.volumes)} vol at packaging: what the ${noun} held at ` +
        `${format.temperature(start.temperature_c)} (${START_TEMPERATURE[start.temperature_source]}) ` +
        `with ${pressure}. Change it in Setup if you know better.`
    )
  }
  const where = conditionsText(estimate, format)
  const from = {
    reading: 'your latest reading',
    record: 'the packaging record',
    target: 'the target pressure, until a reading says otherwise',
    default: 'an assumed temperature',
  }[estimate.conditions?.source ?? 'record']
  const days = estimate.time_constant_days
  if (estimate.method === 'bottles') {
    lines.push(
      `Kept ${where} (${from}), priming sugar takes the bottles to ` +
        `${formatVolumes(estimate.target.volumes)} vol` +
        (days == null
          ? ', but not below 12 °C.'
          : `: about two thirds of what is left every ${trim(days)} days, slower when colder.`)
    )
  } else {
    const settles = estimate.settles_at_volumes
    const paces = kegPaces(estimate)
    lines.push(
      `Kept ${where} (${from}), the ${noun} settles at ` +
        `${settles == null ? 'its equilibrium' : `${vol(settles)} vol`}` +
        (paces
          ? `, closing about two thirds of the gap ${paces} (left on gas, not shaken).`
          : days == null
            ? '.'
            : `, closing about two thirds of the gap every ${trim(days)} days ` +
              '(a full keg left on gas, not shaken).')
    )
    if (paces && (estimate.curves?.length ?? 0) > 1) {
      lines.push(
        `The less ${noun} in a keg, the sooner the gas is through it, so each keg has ` +
          'its own date. That scaling is a rule of thumb.'
      )
    }
  }
  lines.push(
    'Ready is within 0.1 vol of the target. This is an estimate, not a measurement: ' +
      'taste it.'
  )
  return lines
}

const trim = (n: number) => String(Math.round(n * 10) / 10)

/**
 * "every 3 days with 19 L in the keg and every 1.5 days with 9.5 L", from
 * the kegs the record lists; null when it lists none.
 */
function kegPaces(estimate: CarbonationEstimate): string | null {
  const kegs = estimate.kegs ?? []
  if (!kegs.length) return null
  const seen = new Map<number, CarbonationKeg[]>()
  for (const keg of kegs) seen.set(keg.curve, [...(seen.get(keg.curve) ?? []), keg])
  const parts = [...seen.values()].map((group, index) => {
    const volumes = [...new Set(group.map((keg) => litres(keg.volume_l)))].join(' or ')
    return `every ${trim(group[0]!.time_constant_days)} days with ${volumes}${index === 0 ? ' in the keg' : ''}`
  })
  return parts.join(' and ')
}

/** "just now", "25 min ago", "2 h ago", "3 days ago". Empty for a future time. */
export function timeAgo(then: number, now: number = Date.now()): string {
  const minutes = Math.round((now - then) / 60000)
  if (!Number.isFinite(minutes) || minutes < 0) return ''
  if (minutes < 2) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return `${days} ${days === 1 ? 'day' : 'days'} ago`
}
