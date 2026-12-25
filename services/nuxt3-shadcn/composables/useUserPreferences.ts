// composables/useUserPreferences.ts
/**
 * User Preferences Composable
 *
 * The preferences are the install's, not each user's (`GET`/`PUT /settings`,
 * one row for everybody; per-user preferences are an open decision). Any
 * active user reads them. Only a brewer or an admin changes them (#568): a
 * viewer's choices are kept in this browser only and never sent, and the
 * Settings card says so (`localOnly`), rather than a `PUT` the API refuses
 * and nobody sees.
 *
 * The loaded preferences belong to one signed-in account (#660): signing out
 * drops them, the next account loads its own, and this browser's copy is
 * used only for the account that wrote it. A writer's save the server does
 * not take is undone on screen, with a toast saying why.
 *
 * Manages global user settings with localStorage persistence:
 * - Unit system (metric/imperial)
 * - Currency preference
 * - Gravity units (SG/Plato)
 * - Temperature units (Celsius/Fahrenheit)
 * - Volume units (Liters/Gallons)
 * - Weight units (kg/lb)
 * - Pressure shown first (psi/bar; both are always shown, `lib/pressure`)
 *
 * The parts live in `composables/userPreferences/` (#66): the units, the
 * defaults and the option lists (`options.ts`), this browser's copies and
 * the requests (`storage.ts`), the shared state and whose it is
 * (`session.ts`), and the converters and formatters (`units.ts`). This file
 * still exports every name it did.
 */

import { computed, effectScope, watch, type EffectScope } from 'vue'
import { useToast } from '@/composables/useToast'
import { useCurrentUser } from '@/composables/useCurrentUser'
import {
  COLOR_UNIT_OPTIONS,
  CURRENCY_OPTIONS,
  DEFAULT_PREFERENCES,
  GRAVITY_OPTIONS,
  PRESSURE_OPTIONS,
  TEMPERATURE_OPTIONS,
  UNIT_SYSTEM_OPTIONS,
  VOLUME_OPTIONS,
  WEIGHT_OPTIONS,
  type UnitSystem,
  type UserPreferences,
} from './userPreferences/options'
import { accountOf, keepsPreferencesLocal, lastCachedPreferences, mergedPreferences } from './userPreferences/storage'
import {
  onIdentityChange,
  preferencesLoadedFor,
  savePreferencesFor,
  syncPreferences,
  type PreferencesState,
} from './userPreferences/session'
import { unitHelpers } from './userPreferences/units'

export type {
  ColorUnit,
  Currency,
  GravityUnit,
  PressureUnit,
  TemperatureUnit,
  UnitSystem,
  UserPreferences,
  VolumeUnit,
  WeightUnit,
} from './userPreferences/options'
export {
  COLOR_UNIT_OPTIONS,
  CURRENCY_OPTIONS,
  CURRENCY_SYMBOLS,
  GRAVITY_OPTIONS,
  PRESSURE_OPTIONS,
  TEMPERATURE_OPTIONS,
  UNIT_SYSTEM_OPTIONS,
  VOLUME_OPTIONS,
  WEIGHT_OPTIONS,
} from './userPreferences/options'
export type { PersistResult, PreferencesAccount } from './userPreferences/storage'
export {
  accountOf,
  cachedPreferencesFor,
  fetchInstallPreferences,
  keepsPreferencesLocal,
  mergedPreferences,
  ownChoicesFor,
  ownChoicesFrom,
  persistPreferences,
  sendInstallPreferences,
} from './userPreferences/storage'
export type { PreferencesState } from './userPreferences/session'
export {
  onIdentityChange,
  resetPreferencesState,
  savePreferencesFor,
  syncPreferences,
} from './userPreferences/session'


// One watch on the identity for the whole app, outside any component, so it
// outlives whichever component first asked for the preferences.
let identityWatch: EffectScope | null = null

export function useUserPreferences() {
  // Reactive preferences state
  // A copy, never DEFAULT_PREFERENCES itself (#568): the setters below write
  // into this object, so seeding it with the shared one let a first unit
  // change in a fresh browser rewrite the defaults, and Reset then sent the
  // brewer's own choice back as "default". Every value is a string, a
  // number or null, so a shallow copy is a full one.
  const preferences = useState<UserPreferences>('user-preferences', () => ({
    ...DEFAULT_PREFERENCES,
  }))
  // The install's preferences as last read from the server; a viewer's
  // Reset goes back to these.
  const installPreferences = useState<Partial<UserPreferences>>(
    'install-preferences',
    () => ({})
  )
  const state: PreferencesState = { preferences, install: installPreferences }
  const { buildUrl } = useApiConfig()
  const { user, loaded, load: loadCurrentUser } = useCurrentUser()
  const toast = useToast()
  /** True for a viewer: changes stay in this browser (#568). */
  const localOnly = computed(() => keepsPreferencesLocal(user.value))

  // Paint this browser's last copy at once (no flash of the defaults) until
  // the preferences are loaded for whoever is signed in; once they are, they
  // are not overwritten. A copy known to be someone else's is skipped, and
  // loading replaces it anyway.
  const loadPreferences = () => {
    if (!import.meta.client || preferencesLoadedFor() !== undefined) return
    const copy = lastCachedPreferences()
    if (!copy) return
    if (loaded.value && copy.account !== accountOf(user.value)) return
    preferences.value = mergedPreferences(copy.value, {})
  }

  // Pull the server copy (source of truth) so preferences are consistent across
  // browsers/devices, not just within one browser's localStorage. localStorage
  // remains a cache/offline fallback. Runs once per signed-in account.
  const syncFromServer = async () => {
    if (!import.meta.client) return
    await syncPreferences(state, await loadCurrentUser(), buildUrl('/settings'))
  }

  // Keep the change: on the server for a writer (and undo it, with a toast,
  // if the server does not take it), in this browser only for a viewer (#568).
  const savePreferences = async () => {
    if (!import.meta.client) return
    const snapshot = { ...preferences.value }
    // Who is signed in is a cached answer after the first call.
    await savePreferencesFor(state, snapshot, await loadCurrentUser(), {
      url: buildUrl('/settings'),
      toast,
    })
  }

  // Update a single preference
  const updatePreference = <K extends keyof UserPreferences>(
    key: K,
    value: UserPreferences[K]
  ) => {
    preferences.value[key] = value
    savePreferences()
  }

  // Apply unit system preset
  const applyUnitSystem = (system: UnitSystem) => {
    preferences.value.unitSystem = system
    if (system === 'metric') {
      preferences.value.temperatureUnit = 'celsius'
      preferences.value.volumeUnit = 'liters'
      preferences.value.weightUnit = 'kg'
    } else {
      preferences.value.temperatureUnit = 'fahrenheit'
      preferences.value.volumeUnit = 'gallons'
      preferences.value.weightUnit = 'lb'
    }
    savePreferences()
  }

  // Reset to defaults. A viewer cannot change the install's, so theirs goes
  // back to what the install says (their own choices dropped). The VAT rate
  // is not a display unit: Reset leaves it as it is (2.1.1).
  const resetPreferences = () => {
    preferences.value = localOnly.value
      ? mergedPreferences({}, installPreferences.value)
      : { ...DEFAULT_PREFERENCES, vatRate: preferences.value.vatRate ?? null, country: preferences.value.country ?? null }
    savePreferences()
  }

  const {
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
  } = unitHelpers(preferences)

  // Initialize on client: localStorage first (instant), then reconcile with the
  // server copy (source of truth across devices). Signing out drops the
  // loaded preferences, and the next account to sign in gets its own (#660).
  if (import.meta.client) {
    if (!identityWatch) {
      identityWatch = effectScope(true)
      identityWatch.run(() =>
        watch(
          () => [accountOf(user.value), loaded.value] as const,
          ([, isLoaded]) =>
            onIdentityChange(state, user.value, isLoaded, () => {
              syncFromServer()
            })
        )
      )
    }
    loadPreferences()
    syncFromServer()
  }

  return {
    // State
    preferences,
    localOnly,

    // Actions
    loadPreferences,
    syncFromServer,
    savePreferences,
    updatePreference,
    applyUnitSystem,
    resetPreferences,

    // Converters
    convertTemperature,
    convertVolume,
    convertWeight,
    sgToPlato,
    platoToSG,

    // Formatters
    formatTemperature,
    formatVolume,
    formatWeight,
    formatGravity,
    formatCurrency,
    getCurrencySymbol,

    // Options for dropdowns
    CURRENCY_OPTIONS,
    GRAVITY_OPTIONS,
    TEMPERATURE_OPTIONS,
    VOLUME_OPTIONS,
    WEIGHT_OPTIONS,
    COLOR_UNIT_OPTIONS,
    PRESSURE_OPTIONS,
    UNIT_SYSTEM_OPTIONS,
  }
}
