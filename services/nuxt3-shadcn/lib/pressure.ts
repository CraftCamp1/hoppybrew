/**
 * Pressure, said in psi and bar (owner, 12 Dec 2026: "both pressure types
 * everywhere, psi and bar").
 *
 * What is stored does not change: a fermentation profile step's target and a
 * keg's carbonation pressure are psi (`pressure_psi`, `carb_pressure_psi`), a
 * hand-read spunding gauge is bar (`fermentation_readings.pressure_bar`, the
 * FermZilla gauges read bar). Everything that *shows* a pressure says both,
 * in one wording -- "10 psi (0.69 bar)" -- with the preferred unit first; and
 * every box that *takes* one lets the brewer type either (`PressureInput`).
 *
 * 1 bar = 14.5038 psi. psi is shown to at most 1 decimal, bar to 2. The
 * backend words its own notes the same way (`modules/pressure_format.py`).
 */

export type PressureUnit = 'psi' | 'bar'

/** psi in one bar (1 bar = 100 kPa; 1 psi = 6.894757 kPa). */
export const PSI_PER_BAR = 14.5038

/** How many decimals a value in each unit is stored with, when converted. */
const STORE_DECIMALS: Record<PressureUnit, number> = { psi: 2, bar: 4 }
/** How many decimals the input box shows, at most. */
const INPUT_DECIMALS: Record<PressureUnit, number> = { psi: 2, bar: 3 }

type PressureValue = number | string | null | undefined

/** A finite number out of a stored value or a typed one; null for nothing. */
const toNumber = (value: PressureValue): number | null => {
  if (value === null || value === undefined) return null
  const text = typeof value === 'string' ? value.trim().replace(',', '.') : value
  if (text === '') return null
  const n = Number(text)
  return Number.isFinite(n) ? n : null
}

const round = (value: number, decimals: number) => {
  const factor = 10 ** decimals
  return Math.round(value * factor) / factor
}

/** "10", "10.5", "0.689": at most `decimals`, no trailing zeros. */
const trimmed = (value: number, decimals: number) =>
  String(round(value, decimals))

export const psiToBar = (psi: PressureValue): number | null => {
  const n = toNumber(psi)
  return n === null ? null : n / PSI_PER_BAR
}

export const barToPsi = (bar: PressureValue): number | null => {
  const n = toNumber(bar)
  return n === null ? null : n * PSI_PER_BAR
}

/** A value in `from` expressed in `to`. */
const convert = (value: number, from: PressureUnit, to: PressureUnit) =>
  from === to ? value : from === 'psi' ? value / PSI_PER_BAR : value * PSI_PER_BAR

/** "10 psi", "10.8 psi": at most 1 decimal. */
export const formatPsi = (psi: number) => `${trimmed(psi, 1)} psi`

/** "0.69 bar": always 2 decimals. */
export const formatBar = (bar: number) => `${round(bar, 2).toFixed(2)} bar`

/**
 * "10 psi (0.69 bar)", or "0.69 bar (10 psi)" with `first = 'bar'`; null when
 * there is no pressure, so the caller says what an empty cell reads.
 */
export const formatPressure = (
  psi: PressureValue,
  first: PressureUnit = 'psi'
): string | null => {
  const p = toNumber(psi)
  if (p === null) return null
  const bar = p / PSI_PER_BAR
  return first === 'bar'
    ? `${formatBar(bar)} (${formatPsi(p)})`
    : `${formatPsi(p)} (${formatBar(bar)})`
}

/** `formatPressure` for a value stored in bar (a gauge reading). */
export const formatPressureFromBar = (
  bar: PressureValue,
  first: PressureUnit = 'psi'
): string | null => formatPressure(barToPsi(bar), first)

/**
 * What a pressure box shows for a stored value: the value in the unit the box
 * is in, at most 2 decimals for psi and 3 for bar. `''` for nothing stored.
 */
export const pressureInputText = (
  stored: PressureValue,
  storedUnit: PressureUnit,
  shownUnit: PressureUnit
): string => {
  const n = toNumber(stored)
  if (n === null) return ''
  return trimmed(convert(n, storedUnit, shownUnit), INPUT_DECIMALS[shownUnit])
}

/**
 * What to store for what was typed in a pressure box: the typed number in the
 * stored unit (psi to 2 decimals, bar to 4, so a value round-trips back to
 * what was typed). Null for an empty or unreadable box. A decimal comma is
 * read as a point.
 */
export const storedPressure = (
  typed: string,
  shownUnit: PressureUnit,
  storedUnit: PressureUnit
): number | null => {
  const n = toNumber(typed)
  if (n === null) return null
  if (shownUnit === storedUnit) return n
  return round(convert(n, shownUnit, storedUnit), STORE_DECIMALS[storedUnit])
}
