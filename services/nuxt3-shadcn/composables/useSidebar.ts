/**
 * Whether the desktop sidebar is folded down to a rail of icons.
 *
 * Remembered per browser in localStorage, so the choice survives a reload and
 * a phone and a PC each keep their own. Shared state, so the layout, the menu
 * and every nav item read the same value. The app is client-only
 * (`ssr: false`), so reading localStorage at first use cannot cause a
 * hydration mismatch. Guarded on `localStorage` itself rather than
 * `import.meta.client`, which is false under vitest.
 */
export const SIDEBAR_COLLAPSED_KEY = 'hoppybrew_sidebar_collapsed'

export function useSidebar() {
  const collapsed = useState<boolean>('sidebar-collapsed', () => {
    if (typeof localStorage === 'undefined') return false
    try {
      return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1'
    } catch {
      return false
    }
  })

  function setCollapsed(value: boolean) {
    collapsed.value = value
    if (typeof localStorage === 'undefined') return
    try {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, value ? '1' : '0')
    } catch {
      // Private mode or storage full: the rail still folds, it just is not
      // remembered.
    }
  }

  return {
    collapsed,
    setCollapsed,
    toggle: () => setCollapsed(!collapsed.value),
  }
}

/**
 * Whether a sticky page header should fold to one line, with hysteresis so
 * it does not flicker: the header shrinking moves the page, and a single
 * threshold would let that movement flip it straight back.
 */
export function nextCompact(current: boolean, scrollY: number, enterAt = 120, leaveAt = 24): boolean {
  if (current) return scrollY > leaveAt
  return scrollY > enterAt
}
