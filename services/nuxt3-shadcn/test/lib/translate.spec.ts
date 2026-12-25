import { afterEach, describe, expect, it, vi } from 'vitest'
import { runInThisContext } from 'node:vm'
import { LANGUAGE_BOOT_SCRIPT, LANGUAGE_KEY, setLanguage, storedLanguage, tx, uiLocale } from '@/lib/translate'
import { plural } from '@/lib/plural'

afterEach(() => {
  setLanguage('en')
  localStorage.clear()
  delete window.__hoppybrewLanguage
  vi.unstubAllGlobals()
})

describe('tx', () => {
  it('is the English text with its values, without a catalogue', () => {
    expect(tx('Saved')).toBe('Saved')
    expect(tx('{0} of {1}', [2, 5])).toBe('2 of 5')
    expect(tx('Kept{0}', [null])).toBe('Kept')
  })

  it('uses the catalogue, and English for what it does not have', () => {
    setLanguage('sk', { Save: 'Uložiť', '{0} of {1}': '{1}, zobrazené: {0}' })
    expect(tx('Save')).toBe('Uložiť')
    expect(tx('{0} of {1}', [2, 5])).toBe('5, zobrazené: 2')
    expect(tx('Cancel')).toBe('Cancel')
    expect(tx('constructor')).toBe('constructor')
  })

  it('picks the plural form of the language', () => {
    setLanguage('sk', { '{0} batches': { one: '{0} várka', few: '{0} várky', many: '{0} várky', other: '{0} várok' } })
    expect([1, 3, 5, 0].map((n) => plural(n, 'batch', 'batches'))).toEqual(['1 várka', '3 várky', '5 várok', '0 várok'])
    expect(plural(1, 'recipe')).toBe('1 recipe')
  })

  it('looks a value up only where the translation asks for it', () => {
    setLanguage('sk', { beer: 'pivo', 'Next {0} ready': 'Najbližšie: {0:t}', 'About {0}': 'O: {0}' })
    expect(tx('Next {0} ready', ['beer'])).toBe('Najbližšie: pivo')
    expect(tx('About {0}', ['beer'])).toBe('O: beer')
  })

  it('tells two meanings of a word apart', () => {
    expect(tx('Close##alike')).toBe('Close')
    setLanguage('sk', { Close: 'Zavrieť', 'Close##alike': 'Podobné' })
    expect([tx('Close'), tx('Close##alike')]).toEqual(['Zavrieť', 'Podobné'])
  })
})

describe('the choice', () => {
  it('leaves English dates as they were', () => {
    expect([uiLocale('en-GB'), uiLocale()]).toEqual(['en-GB', undefined])
    setLanguage('sk')
    expect([uiLocale('en-GB'), uiLocale()]).toEqual(['sk', 'sk'])
  })

  it('reads anything it does not know as English', () => {
    localStorage.setItem(LANGUAGE_KEY, '../x')
    expect(storedLanguage()).toBe('en')
  })

  const boot = (status: number, body: string) => {
    const asked: string[] = []
    vi.stubGlobal('XMLHttpRequest', class {
      status = status
      responseText = body
      open(_method: string, url: string) { asked.push(url) }
      send() {}
    })
    runInThisContext(LANGUAGE_BOOT_SCRIPT)
    return asked
  }

  it('loads the catalogue before the app, and nothing for English', () => {
    expect(boot(200, '{}')).toEqual([])
    localStorage.setItem(LANGUAGE_KEY, 'sk')
    expect(boot(200, '{"Save":"Uložiť"}')).toEqual(['/locales/sk.json'])
    expect(window.__hoppybrewLanguage).toEqual({ code: 'sk', words: { Save: 'Uložiť' } })
  })

  it('stays English when the file is missing or broken', () => {
    localStorage.setItem(LANGUAGE_KEY, 'sk')
    boot(404, 'no')
    boot(200, '<html>')
    expect(window.__hoppybrewLanguage).toBeUndefined()
  })
})
