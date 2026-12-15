/**
 * The colour scale the brewer reads (Settings, "Color unit"): EBC until it
 * says SRM. Shown through `storedColourIn` (`lib/colour`), which converts the
 * stored SRM figure. Used by the recipe page, the recipe list and the
 * ingredient dialog, so one setting moves every colour on them.
 */
import { computed, type ComputedRef } from 'vue'
import type { ColorUnit } from '@/composables/userPreferences/options'
import { useUserPreferences } from '@/composables/useUserPreferences'

export const useColourUnit = (): ComputedRef<ColorUnit> => {
  const { preferences } = useUserPreferences()
  return computed(() => (preferences.value?.colorUnit === 'srm' ? 'srm' : 'ebc'))
}

/** How a colour unit is written beside a number: "EBC", "SRM". */
export const colourUnitLabel = (unit: ColorUnit): string => unit.toUpperCase()
