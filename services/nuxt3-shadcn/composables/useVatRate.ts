/**
 * The install's VAT rate (Settings, 2.1.1) as a fraction, or null when none
 * is set. The shopping list's totals with VAT use it for the items still
 * wanted; an order's rows keep their own rate (`orderTotals.ts`).
 */
import { computed, type ComputedRef } from 'vue'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { vatFraction } from '@/composables/userPreferences/options'

export const useVatRate = (): ComputedRef<number | null> => {
  const { preferences } = useUserPreferences()
  return computed(() => vatFraction(preferences.value?.vatRate))
}
