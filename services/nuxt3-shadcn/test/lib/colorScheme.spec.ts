/**
 * The stored light/dark choice is applied before the app boots (#694).
 *
 * COLOR_SCHEME_BOOT_SCRIPT is inlined into the HTML shell; it is run here the
 * way the browser runs it, against jsdom's <html>.
 */
import { runInThisContext } from 'node:vm'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { COLOR_SCHEME_BOOT_SCRIPT, COLOR_SCHEME_KEY, isDarkPreference } from '@/lib/colorScheme'

const systemDark = (dark: boolean) =>
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({ matches: dark && query.includes('dark'), media: query }))
  )

const boot = () => {
  document.documentElement.classList.remove('dark')
  runInThisContext(COLOR_SCHEME_BOOT_SCRIPT)
  return document.documentElement.classList.contains('dark')
}

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.documentElement.classList.remove('dark')
})

describe('the boot script', () => {
  it('uses the key useDark() stores the choice under', () => {
    expect(COLOR_SCHEME_KEY).toBe('vueuse-color-scheme')
  })

  it('goes dark when the choice is dark, whatever the system says', () => {
    systemDark(false)
    localStorage.setItem(COLOR_SCHEME_KEY, 'dark')
    expect(boot()).toBe(true)
  })

  it('stays light when the choice is light, whatever the system says', () => {
    systemDark(true)
    localStorage.setItem(COLOR_SCHEME_KEY, 'light')
    expect(boot()).toBe(false)
  })

  it.each([
    ['auto', true],
    ['auto', false],
    [null, true],
    [null, false],
  ])('follows the system when the choice is %s (system dark: %s)', (stored, dark) => {
    systemDark(dark)
    if (stored) localStorage.setItem(COLOR_SCHEME_KEY, stored)
    expect(boot()).toBe(dark)
  })

  it('does not throw when storage is blocked', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('SecurityError')
    })
    expect(boot()).toBe(false)
  })

  it('agrees with isDarkPreference', () => {
    for (const stored of ['dark', 'light', 'auto', null, 'junk']) {
      for (const dark of [true, false]) {
        systemDark(dark)
        localStorage.clear()
        if (stored) localStorage.setItem(COLOR_SCHEME_KEY, stored)
        expect(boot(), `${stored} / system dark ${dark}`).toBe(isDarkPreference(stored, dark))
      }
    }
  })
})
