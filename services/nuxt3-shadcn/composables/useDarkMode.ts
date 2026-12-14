import { effectScope, type WritableComputedRef } from 'vue'
import { useDark, useToggle } from '@vueuse/core'
import { COLOR_SCHEME_KEY } from '@/lib/colorScheme'

/**
 * The app's one light/dark switch (#694).
 *
 * It used to be a `useDark()` inside the sidebar, so the theme only applied
 * on pages that render the sidebar -- not on `/login`. Now
 * plugins/darkMode.client.ts starts it when the app boots, for every page,
 * and the sidebar's toggle reads this same instance.
 *
 * One instance in a detached effect scope: it is never torn down when a
 * component that used it unmounts (the phone menu closing, a layout change),
 * so the watcher that writes the `dark` class on <html> lives as long as the
 * app does.
 */
export interface DarkMode {
  isDark: WritableComputedRef<boolean>
  toggleDark: (value?: boolean) => boolean
}

let instance: DarkMode | undefined

export function useDarkMode(): DarkMode {
  if (!instance) {
    instance = effectScope(true).run(() => {
      const isDark = useDark({ storageKey: COLOR_SCHEME_KEY })
      return { isDark, toggleDark: useToggle(isDark) }
    })!
  }
  return instance
}
