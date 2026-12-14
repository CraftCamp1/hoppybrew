/**
 * Where the light/dark choice lives, and the few lines that apply it before
 * the app exists (#694).
 *
 * `useDark()` from VueUse keeps the choice in localStorage under
 * `vueuse-color-scheme`: 'dark', 'light', or 'auto' (follow the system). It
 * only applies it once a component calls it, and until #694 the only caller
 * was the sidebar -- so `/login`, which has no layout, never went dark, and
 * every page painted light first and flipped once the app had booted.
 *
 * The app is a SPA: the HTML shell is painted before any of the app's
 * JavaScript has loaded. COLOR_SCHEME_BOOT_SCRIPT is inlined into that shell's
 * <head> (nuxt.config.ts), so the `dark` class is on <html> before the first
 * paint of every page; `useDarkMode()` (started by plugins/darkMode.client.ts)
 * then takes over and keeps it in step with the toggle.
 */

/** VueUse's default storage key for useDark/useColorMode. Kept as is, so a
 *  choice made before #694 still applies. */
export const COLOR_SCHEME_KEY = 'vueuse-color-scheme'

/**
 * The rule useDark() applies: an explicit 'dark' or 'light' wins; anything
 * else ('auto', nothing stored, junk) follows the system setting.
 */
export const isDarkPreference = (
  stored: string | null,
  systemPrefersDark: boolean
): boolean => {
  if (stored === 'dark') return true
  if (stored === 'light') return false
  return systemPrefersDark
}

/**
 * The same rule as a self-contained script for the HTML shell. It must not
 * throw where localStorage is blocked (a private window, a locked-down
 * browser): the page then simply starts light, as it did before.
 */
export const COLOR_SCHEME_BOOT_SCRIPT = `(function(){try{var s=localStorage.getItem(${JSON.stringify(
  COLOR_SCHEME_KEY
)});var d=s==='dark'||(s!=='light'&&window.matchMedia('(prefers-color-scheme: dark)').matches);if(d)document.documentElement.classList.add('dark')}catch(e){}})()`
