/**
 * The beer as brewed: the recipe's figures re-worked from what was measured.
 *
 * The backend derives them on every read (`batch.as_brewed`, from
 * `modules/as_brewed.py`): the FG at the recipe's attenuation from the
 * measured OG, the ABV from those, the bitterness and colour moved by the
 * volume actually made. This file only formats them, for the one-line KPIs
 * above the fermentation chart and the results card at the end.
 *
 * The house rule holds: a figure the measurements cannot support is "not
 * recorded", never the recipe's number passed off as a result.
 */

import { efficiencyRows, type BrewLosses } from '@/composables/brewVolumes'
import { tx } from '@/lib/translate'

export type AsBrewedStatus = 'measured' | 'expected' | 'not_recorded'

export interface AsBrewedFigure {
  // `abv_fermented` is a back-sweetened cider's: the ABV the fermentation
  // made, beside `abv`, which is then the final one (docs/beverage-types.md).
  key: 'og' | 'fg' | 'abv_fermented' | 'abv' | 'attenuation' | 'ibu' | 'colour' | 'bu_gu'
  label: string
  unit: string
  value: number | null
  planned: number | null
  status: AsBrewedStatus
  note: string | null
}

export interface AsBrewed {
  basis: 'post_boil' | 'fermenter' | null
  figures: AsBrewedFigure[]
}

/**
 * A row of the results table: one of the backend's figures, or the measured
 * brewhouse efficiency, which comes from `batch.brew_losses` (#457).
 */
export type AsBrewedRowKey = AsBrewedFigure['key'] | 'brewhouse_efficiency'

const DIGITS: Record<AsBrewedRowKey, number> = {
  og: 3,
  fg: 3,
  abv_fermented: 1,
  abv: 1,
  attenuation: 0,
  ibu: 0,
  colour: 0,
  bu_gu: 2,
  brewhouse_efficiency: 1,
}

/** A figure's number with its unit, as the brewer reads it; null for none. */
export function formatFigure(
  key: AsBrewedRowKey,
  value: number | null | undefined,
  unit = ''
): string | null {
  if (value == null || !Number.isFinite(value)) return null
  const text = value.toFixed(DIGITS[key] ?? 1)
  if (!unit) return text
  return unit === '%' ? `${text} %` : `${text} ${unit}`
}

export interface AsBrewedRow {
  key: AsBrewedRowKey
  label: string
  status: AsBrewedStatus
  value: string | null
  planned: string | null
  /** "+0.4 % on the recipe", when both sides are known and they differ. */
  change: string | null
  note: string | null
}

type RowFigure = Omit<AsBrewedFigure, 'key'> & { key: AsBrewedRowKey }

function toRow(f: RowFigure): AsBrewedRow {
  let change: string | null = null
  if (f.value != null && f.planned != null) {
    const digits = DIGITS[f.key] ?? 1
    const diff = Number((f.value - f.planned).toFixed(digits))
    if (diff !== 0) {
      const sign = diff > 0 ? '+' : '−'
      change = `${sign}${formatFigure(f.key, Math.abs(diff), f.unit)}`
    }
  }
  return {
    key: f.key,
    label: tx(f.label),
    status: f.status,
    value: formatFigure(f.key, f.value, f.unit),
    planned: formatFigure(f.key, f.planned, f.unit),
    change,
    note: f.note && tx(f.note),
  }
}

/** Every figure, formatted, in the order the backend gives them. */
export function asBrewedRows(asBrewed: AsBrewed | null | undefined): AsBrewedRow[] {
  return (asBrewed?.figures ?? []).map(toRow)
}

/**
 * The measured brewhouse efficiency against the recipe's planned one (#457),
 * as a row of the same table, or null when the batch carries no losses.
 *
 * Measured from the OG, the volume into the fermenter and the grain bill by
 * the backend (`brew_losses.brewhouse_efficiency`); this only formats it.
 * Missing inputs read "not recorded" with what is needed, and an impossible
 * figure says to check the OG and the volumes -- the same sentences as the
 * wort card (`efficiencyRows`).
 */
export function brewhouseEfficiencyRow(losses: BrewLosses | null | undefined): AsBrewedRow | null {
  if (!losses?.brewhouse_efficiency) return null
  const figure = losses.brewhouse_efficiency
  const recorded = figure.status === 'recorded' && figure.pct != null
  const note = efficiencyRows(losses).find((r) => r.key === 'brewhouse')?.note ?? null
  return toRow({
    key: 'brewhouse_efficiency',
    label: tx('Brewhouse efficiency'),
    unit: '%',
    value: recorded ? figure.pct : null,
    planned: losses.planned_efficiency_pct ?? null,
    status: recorded ? 'measured' : 'not_recorded',
    note: recorded ? null : note,
  })
}

/**
 * The results table: the backend's figures, with the brewhouse efficiency
 * right after the OG it explains.
 */
export function resultRows(
  asBrewed: AsBrewed | null | undefined,
  losses: BrewLosses | null | undefined
): AsBrewedRow[] {
  const rows = asBrewedRows(asBrewed)
  const efficiency = brewhouseEfficiencyRow(losses)
  if (!efficiency) return rows
  const og = rows.findIndex((r) => r.key === 'og')
  rows.splice(og + 1, 0, efficiency)
  return rows
}

export interface AsBrewedKpi {
  key: AsBrewedFigure['key']
  label: string
  value: string
  status: AsBrewedStatus
  title: string
}

const KPI_LABELS: Partial<Record<AsBrewedFigure['key'], string>> = {
  og: 'OG',
  fg: 'FG',
  abv_fermented: tx('Fermented ABV'),
  abv: 'ABV',
  ibu: '',
  colour: '',
}

/**
 * The few figures that belong next to the chart: where the beer started and
 * where it is heading. Only the ones that exist -- the strip has no room for
 * "not recorded", and the results card says it in full.
 */
export function asBrewedKpis(asBrewed: AsBrewed | null | undefined): AsBrewedKpi[] {
  const out: AsBrewedKpi[] = []
  for (const f of asBrewed?.figures ?? []) {
    if (!(f.key in KPI_LABELS) || f.value == null) continue
    const value = formatFigure(f.key, f.value, f.unit)
    if (value == null) continue
    const planned = formatFigure(f.key, f.planned, f.unit)
    const how =
      f.status === 'measured'
        ? tx('Measured')
        : tx('Expected from what was measured on brew day')
    out.push({
      key: f.key,
      // A back-sweetened cider has two ABVs: the plain one is then the final.
      label: f.key === 'abv' && f.label === 'Final ABV' ? tx(f.label) : KPI_LABELS[f.key] ?? '',
      value,
      status: f.status,
      title: `${tx(f.label)}: ${how}${planned ? tx('; the recipe planned {0}', [planned]) : ''}.${f.note ? ` ${tx(f.note)}` : ''}`,
    })
  }
  return out
}

/** True when there is anything as-brewed to show at all. */
export function hasAsBrewed(asBrewed: AsBrewed | null | undefined): boolean {
  return (asBrewed?.figures ?? []).some((f) => f.value != null)
}
