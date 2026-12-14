/**
 * The preferences' units and currencies: the types, the defaults, and the
 * lists the Settings card offers. Moved out of `useUserPreferences.ts` (#66),
 * which still exports every name it did.
 */
import type { PressureUnit } from '@/lib/pressure'

export type UnitSystem = 'metric' | 'imperial'
export type GravityUnit = 'sg' | 'plato'
export type TemperatureUnit = 'celsius' | 'fahrenheit'
export type VolumeUnit = 'liters' | 'gallons'
export type WeightUnit = 'kg' | 'lb'
export type ColorUnit = 'ebc' | 'srm'
export type { PressureUnit }
export type Currency = 'EUR' | 'USD' | 'GBP' | 'CZK' | 'PLN' | 'SEK' | 'NOK' | 'DKK'

export interface UserPreferences {
  unitSystem: UnitSystem
  currency: Currency
  gravityUnit: GravityUnit
  temperatureUnit: TemperatureUnit
  volumeUnit: VolumeUnit
  weightUnit: WeightUnit
  colorUnit: ColorUnit
  pressureUnit: PressureUnit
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
})

// Currency symbols for display
export const CURRENCY_SYMBOLS: Record<Currency, string> = {
  EUR: '€',
  USD: '$',
  GBP: '£',
  CZK: 'Kč',
  PLN: 'zł',
  SEK: 'kr',
  NOK: 'kr',
  DKK: 'kr',
}

// Currency labels for dropdowns.
// USD is intentionally not offered as a selectable option — the app is
// EUR-first per FRONTEND_ARCHITECTURE.md ("European Standards": EUR (€) not
// USD ($)). The type/symbol are kept so any legacy stored value still renders.
export const CURRENCY_OPTIONS: { value: Currency; label: string }[] = [
  { value: 'EUR', label: '€ EUR (Euro)' },
  { value: 'GBP', label: '£ GBP (British Pound)' },
  { value: 'CZK', label: 'Kč CZK (Czech Koruna)' },
  { value: 'PLN', label: 'zł PLN (Polish Złoty)' },
  { value: 'SEK', label: 'kr SEK (Swedish Krona)' },
  { value: 'NOK', label: 'kr NOK (Norwegian Krone)' },
  { value: 'DKK', label: 'kr DKK (Danish Krone)' },
]

// Gravity unit labels
export const GRAVITY_OPTIONS: { value: GravityUnit; label: string }[] = [
  { value: 'sg', label: 'Specific Gravity (SG)' },
  { value: 'plato', label: 'Degrees Plato (°P)' },
]

// Temperature unit labels
export const TEMPERATURE_OPTIONS: { value: TemperatureUnit; label: string }[] = [
  { value: 'celsius', label: 'Celsius (°C)' },
  { value: 'fahrenheit', label: 'Fahrenheit (°F)' },
]

// Volume unit labels
export const VOLUME_OPTIONS: { value: VolumeUnit; label: string }[] = [
  { value: 'liters', label: 'Liters (L)' },
  { value: 'gallons', label: 'Gallons (gal)' },
]

// Weight unit labels
export const WEIGHT_OPTIONS: { value: WeightUnit; label: string }[] = [
  { value: 'kg', label: 'Kilograms (kg)' },
  { value: 'lb', label: 'Pounds (lb)' },
]

// Beer colour unit labels (EBC = European standard, SRM = US standard)
export const COLOR_UNIT_OPTIONS: { value: ColorUnit; label: string }[] = [
  { value: 'ebc', label: 'EBC (European)' },
  { value: 'srm', label: 'SRM (US)' },
]

// Which pressure unit is said first. Both are always shown ("10 psi (0.69
// bar)"), so the metric/imperial preset leaves this alone.
export const PRESSURE_OPTIONS: { value: PressureUnit; label: string }[] = [
  { value: 'psi', label: 'psi first: 10 psi (0.69 bar)' },
  { value: 'bar', label: 'bar first: 0.69 bar (10 psi)' },
]

// Unit system presets
export const UNIT_SYSTEM_OPTIONS: { value: UnitSystem; label: string }[] = [
  { value: 'metric', label: 'Metric (kg, L, °C)' },
  { value: 'imperial', label: 'Imperial (lb, gal, °F)' },
]
