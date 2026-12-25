/**
 * The unit converters and formatters `useUserPreferences()` returns; the
 * formatters read the preferences at each call. Moved out of
 * `useUserPreferences.ts` (#66).
 */
import type { Ref } from 'vue'
import {
  CURRENCY_SYMBOLS,
  type TemperatureUnit,
  type UserPreferences,
  type VolumeUnit,
  type WeightUnit,
} from './options'
import { uiLocale } from '@/lib/translate'

export function unitHelpers(preferences: Ref<UserPreferences>) {
  // ---------------------------------------------------------------------------
  // Conversion Helpers
  // ---------------------------------------------------------------------------

  // Temperature conversions
  const convertTemperature = (value: number, from: TemperatureUnit, to: TemperatureUnit): number => {
    if (from === to) return value
    if (from === 'celsius' && to === 'fahrenheit') {
      return (value * 9) / 5 + 32
    }
    return ((value - 32) * 5) / 9
  }

  const formatTemperature = (celsius: number): string => {
    if (preferences.value.temperatureUnit === 'fahrenheit') {
      return `${Math.round(convertTemperature(celsius, 'celsius', 'fahrenheit'))}°F`
    }
    return `${Math.round(celsius)}°C`
  }

  // Volume conversions
  const convertVolume = (value: number, from: VolumeUnit, to: VolumeUnit): number => {
    if (from === to) return value
    if (from === 'liters' && to === 'gallons') {
      return value * 0.264172
    }
    return value * 3.78541
  }

  const formatVolume = (liters: number): string => {
    if (preferences.value.volumeUnit === 'gallons') {
      return `${convertVolume(liters, 'liters', 'gallons').toFixed(2)} gal`
    }
    return `${liters.toFixed(2)} L`
  }

  // Weight conversions
  const convertWeight = (value: number, from: WeightUnit, to: WeightUnit): number => {
    if (from === to) return value
    if (from === 'kg' && to === 'lb') {
      return value * 2.20462
    }
    return value / 2.20462
  }

  const formatWeight = (kg: number): string => {
    if (preferences.value.weightUnit === 'lb') {
      return `${convertWeight(kg, 'kg', 'lb').toFixed(2)} lb`
    }
    return `${kg.toFixed(2)} kg`
  }

  // Gravity conversions
  const sgToPlato = (sg: number): number => {
    // Balling formula approximation
    return (-1 * 616.868) + (1111.14 * sg) - (630.272 * sg * sg) + (135.997 * sg * sg * sg)
  }

  const platoToSG = (plato: number): number => {
    // Reverse approximation
    return 1 + (plato / (258.6 - ((plato / 258.2) * 227.1)))
  }

  const formatGravity = (sg: number): string => {
    if (preferences.value.gravityUnit === 'plato') {
      return `${sgToPlato(sg).toFixed(1)}°P`
    }
    return sg.toFixed(3)
  }

  // Currency formatting
  const formatCurrency = (amount: number, _sourceCurrency?: string): string => {
    const currency = preferences.value.currency
    // Note: This doesn't do currency conversion, just formats with the preferred currency symbol
    // Full currency conversion would require exchange rate API
    return new Intl.NumberFormat(uiLocale('en-US'), {
      style: 'currency',
      currency,
    }).format(amount)
  }

  const getCurrencySymbol = (): string => {
    return CURRENCY_SYMBOLS[preferences.value.currency]
  }

  return {
    convertTemperature,
    convertVolume,
    convertWeight,
    sgToPlato,
    platoToSG,
    formatTemperature,
    formatVolume,
    formatWeight,
    formatGravity,
    formatCurrency,
    getCurrencySymbol,
  }
}
