import { useDarkMode } from '@/composables/useDarkMode'

/**
 * Applies the stored light/dark choice on every page, `/login` included
 * (#694). The inline script in the HTML shell (lib/colorScheme.ts) already
 * set the class before the first paint; this keeps it in step from here on.
 */
export default defineNuxtPlugin(() => {
  useDarkMode()
})
