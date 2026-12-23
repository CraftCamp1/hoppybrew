/**
 * Style names to suggest in the Tasting Journal: the ones used in it, and the
 * catalogue's. The names are kept in localStorage, so they are there without a
 * connection too.
 */
import { computed, ref, type Ref } from 'vue'
import { useBeerStyles } from '@/composables/useBeerStyles'
import type { JournalFields } from '@/lib/journal/entries'

const KEY = 'hoppybrew-journal-styles'

function stored(): string[] {
  try {
    const names = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(names) ? names.filter((name) => typeof name === 'string') : []
  } catch {
    return []
  }
}

export function useJournalStyles(entries: Readonly<Ref<readonly JournalFields[]>>) {
  const names = ref(stored())

  /** From the server; a failure leaves what is known. */
  async function loadStyles() {
    try {
      const styles = await useBeerStyles().fetchAllStyles()
      names.value = styles.map(({ name }) => name)
      localStorage.setItem(KEY, JSON.stringify(names.value))
    } catch {
      // They are only suggestions.
    }
  }

  const styles = computed(() =>
    [...new Set([...entries.value.map(({ style }) => style ?? ''), ...names.value])].filter(Boolean).sort((a, b) => a.localeCompare(b))
  )
  return { styles, loadStyles }
}
