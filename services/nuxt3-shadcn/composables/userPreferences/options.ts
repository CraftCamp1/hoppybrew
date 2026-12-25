/**
 * The preferences' units and currencies: the types, the defaults, and the
 * lists the Settings card offers. Moved out of `useUserPreferences.ts` (#66),
 * which still exports every name it did.
 */
import type { PressureUnit } from '@/lib/pressure'
import { tx } from '@/lib/translate'

export type UnitSystem = 'metric' | 'imperial'
export type GravityUnit = 'sg' | 'plato'
export type TemperatureUnit = 'celsius' | 'fahrenheit'
export type VolumeUnit = 'liters' | 'gallons'
export type WeightUnit = 'kg' | 'lb'
export type ColorUnit = 'ebc' | 'srm'
export type { PressureUnit }
export type Currency = 'EUR' | 'USD' | 'GBP' | 'CHF' | 'CZK' | 'PLN' | 'SEK' | 'NOK' | 'DKK'

export interface UserPreferences {
  unitSystem: UnitSystem
  currency: Currency
  gravityUnit: GravityUnit
  temperatureUnit: TemperatureUnit
  volumeUnit: VolumeUnit
  weightUnit: WeightUnit
  colorUnit: ColorUnit
  pressureUnit: PressureUnit
  /**
   * The install's VAT rate as a percentage (21), or null for none (2.1.1).
   * Until then a fixed 20 % default was built in and could not be changed.
   * An install with orders at that old rate reads 20 until it chooses
   * (backend `modules/vat_setting.py`).
   */
  vatRate: number | null
  /** Where the brewer lives, as a code (SK), or null. Shops that deliver there come first. */
  country: string | null
}

// Frozen, so a write that reaches it by mistake fails loudly instead of
// quietly changing what Reset to Defaults resets to (#568).
export const DEFAULT_PREFERENCES: Readonly<UserPreferences> = Object.freeze({
  unitSystem: 'metric',
  currency: 'EUR',
  gravityUnit: 'sg',
  temperatureUnit: 'celsius',
  volumeUnit: 'liters',
  weightUnit: 'kg',
  colorUnit: 'ebc',
  pressureUnit: 'psi',
  vatRate: null,
  country: null,
})

/** A stored `vatRate` (a percentage) as a fraction, or null for none or nonsense. */
export const vatFraction = (percent: unknown): number | null => {
  if (percent === null || percent === undefined || percent === '') return null
  const value = typeof percent === 'number' ? percent : parseFloat(String(percent))
  return Number.isFinite(value) && value >= 0 && value <= 100 ? value / 100 : null
}

/**
 * What the Settings box holds, as a `vatRate`: a blank box is none, "21" or
 * "7,7" a percentage. `undefined` for anything that is not a rate (the box
 * keeps the old value).
 */
export const parseVatRateInput = (text: string): number | null | undefined => {
  const trimmed = text.trim().replace('%', '').trim()
  if (trimmed === '') return null
  const value = Number(trimmed.replace(',', '.'))
  if (!Number.isFinite(value) || value < 0 || value > 100) return undefined
  return Math.round(value * 100) / 100
}

// Currency symbols for display
export const CURRENCY_SYMBOLS: Record<Currency, string> = {
  EUR: '€',
  USD: '$',
  GBP: '£',
  CHF: 'CHF',
  CZK: 'Kč',
  PLN: 'zł',
  SEK: 'kr',
  NOK: 'kr',
  DKK: 'kr',
}

// Currency labels for dropdowns. EUR first (the app's default); USD and CHF
// joined the list in 2.1.1.
export const CURRENCY_OPTIONS: { value: Currency; label: string }[] = [
  { value: 'EUR', label: '€ EUR (Euro)' },
  { value: 'USD', label: tx('$ USD (US Dollar)') },
  { value: 'GBP', label: tx('£ GBP (British Pound)') },
  { value: 'CHF', label: tx('CHF (Swiss Franc)') },
  { value: 'CZK', label: tx('Kč CZK (Czech Koruna)') },
  { value: 'PLN', label: tx('zł PLN (Polish Złoty)') },
  { value: 'SEK', label: tx('kr SEK (Swedish Krona)') },
  { value: 'NOK', label: tx('kr NOK (Norwegian Krone)') },
  { value: 'DKK', label: tx('kr DKK (Danish Krone)') },
]

// Gravity unit labels
export const GRAVITY_OPTIONS: { value: GravityUnit; label: string }[] = [
  { value: 'sg', label: tx('Specific Gravity (SG)') },
  { value: 'plato', label: tx('Degrees Plato (°P)') },
]

// Temperature unit labels
export const TEMPERATURE_OPTIONS: { value: TemperatureUnit; label: string }[] = [
  { value: 'celsius', label: tx('Celsius (°C)') },
  { value: 'fahrenheit', label: tx('Fahrenheit (°F)') },
]

// Volume unit labels
export const VOLUME_OPTIONS: { value: VolumeUnit; label: string }[] = [
  { value: 'liters', label: tx('Liters (L)') },
  { value: 'gallons', label: tx('Gallons (gal)') },
]

// Weight unit labels
export const WEIGHT_OPTIONS: { value: WeightUnit; label: string }[] = [
  { value: 'kg', label: tx('Kilograms (kg)') },
  { value: 'lb', label: tx('Pounds (lb)') },
]

// Beer colour unit labels (EBC = European standard, SRM = US standard)
export const COLOR_UNIT_OPTIONS: { value: ColorUnit; label: string }[] = [
  { value: 'ebc', label: tx('EBC (European)') },
  { value: 'srm', label: tx('SRM (US)') },
]

// Which pressure unit is said first. Both are always shown ("10 psi (0.69
// bar)"), so the metric/imperial preset leaves this alone.
export const PRESSURE_OPTIONS: { value: PressureUnit; label: string }[] = [
  { value: 'psi', label: tx('psi first: 10 psi (0.69 bar)') },
  { value: 'bar', label: tx('bar first: 0.69 bar (10 psi)') },
]

// Unit system presets
export const UNIT_SYSTEM_OPTIONS: { value: UnitSystem; label: string }[] = [
  { value: 'metric', label: tx('Metric (kg, L, °C)') },
  { value: 'imperial', label: tx('Imperial (lb, gal, °F)') },
]
