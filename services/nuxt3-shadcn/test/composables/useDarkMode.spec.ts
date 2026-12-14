/**
 * One app-wide light/dark switch (#694): the instance the plugin starts is the
 * one the sidebar toggles, and it writes the class on <html>.
 */
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import { useDarkMode } from '@/composables/useDarkMode'
import { COLOR_SCHEME_KEY } from '@/lib/colorScheme'

afterEach(() => {
  useDarkMode().isDark.value = false
})

describe('useDarkMode', () => {
  it('is a single instance', () => {
    expect(useDarkMode()).toBe(useDarkMode())
  })

  it('applies and stores the choice', async () => {
    const { isDark, toggleDark } = useDarkMode()
    isDark.value = false
    await nextTick()
    toggleDark()
    await nextTick()
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(localStorage.getItem(COLOR_SCHEME_KEY)).toBe('dark')
    toggleDark()
    await nextTick()
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })
})
