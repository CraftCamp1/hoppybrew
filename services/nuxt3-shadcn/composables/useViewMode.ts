import type { Ref } from 'vue'

/**
 * Persisted list/grid view-mode toggle (issue #123).
 *
 * Returns a ref whose value is remembered across reloads in localStorage, keyed
 * per page. Generic over the page's own mode union ('grid' | 'table',
 * 'table' | 'cards', ...). One shared ref per key so every component on a page
 * stays in sync.
 *
 * @param key         stable per-page id (e.g. "products", "beer-styles")
 * @param defaultMode value used on first visit / when nothing is stored
 * @param valid       optional allow-list; a stored value outside it is ignored
 */
const cache = new Map<string, Ref<string>>()

export function useViewMode<T extends string>(
  key: string,
  defaultMode: T,
  valid?: readonly T[]
): Ref<T> {
  const existing = cache.get(key)
  if (existing) return existing as Ref<T>

  const storageKey = `hoppybrew_viewmode_${key}`
  let initial: T = defaultMode
  if (typeof localStorage !== 'undefined') {
    const saved = localStorage.getItem(storageKey) as T | null
    if (saved && (!valid || valid.includes(saved))) {
      initial = saved
    }
  }

  const mode = ref(initial) as Ref<T>
  watch(mode, (value) => {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(storageKey, value)
    }
  })

  cache.set(key, mode as Ref<string>)
  return mode
}
