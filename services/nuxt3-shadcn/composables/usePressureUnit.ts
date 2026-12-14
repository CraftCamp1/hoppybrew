/**
 * The pressure unit shown first (`lib/pressure`): the install's preference
 * (Settings, "Pressure shown first"), psi until it says bar. Every pressure is
 * shown in both units either way; this only picks the order, and the unit a
 * pressure box starts in.
 */
import { computed, type ComputedRef } from 'vue'
import type { PressureUnit } from '@/lib/pressure'
import { useUserPreferences } from '@/composables/useUserPreferences'

export const usePressureUnit = (): ComputedRef<PressureUnit> => {
  const { preferences } = useUserPreferences()
  return computed(() => (preferences.value?.pressureUnit === 'bar' ? 'bar' : 'psi'))
}
