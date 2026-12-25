/** The country the brewer lives in (Settings), or null until it is chosen. */
import { computed } from 'vue'
import { useUserPreferences } from '@/composables/useUserPreferences'

export function useHomeCountry() {
  const { preferences, updatePreference, syncFromServer } = useUserPreferences()
  const home = computed(() => {
    const code = preferences.value?.country
    return typeof code === 'string' && /^[A-Z]{2}$/.test(code) ? code : null
  })
  return { home, setHome: (code: string | null) => updatePreference('country', code), loadHome: syncFromServer }
}
