/**
 * The language of the app's own words.
 *
 * English is the source: a text is written in English where it is used, and a
 * catalogue (`public/locales/<code>.json`) maps it to another language. What a
 * catalogue does not have is shown in English, so a language can grow bit by
 * bit and a new screen is never blank.
 *
 * Templates need nothing: the build looks up their texts (`i18n/templates.ts`).
 * A text in a script is wrapped by hand, `tx('Saved')`, or `tx('{0} of {1}',
 * [done, all])`. That works in a constant too: the catalogue is there before
 * any of the app's code runs (LANGUAGE_BOOT_SCRIPT).
 *
 * What a brewer typed (a recipe's name, a note) is never looked up.
 */

/** One text, or its plural forms by `Intl.PluralRules` category. */
export type Translation = string | Partial<Record<Intl.LDMLPluralRule, string>>
export type Catalogue = Record<string, Translation>

export const LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'sk', name: 'Slovenčina' },
  { code: 'cs', name: 'Čeština' },
] as const
export type LanguageCode = (typeof LANGUAGES)[number]['code']

/** The choice is this browser's, so the sign-in page has it too. */
export const LANGUAGE_KEY = 'hoppybrew-language'

export const isLanguage = (code: unknown): code is LanguageCode =>
  LANGUAGES.some((language) => language.code === code)

let language: LanguageCode = 'en'
let catalogue: Catalogue = {}
let plurals = new Intl.PluralRules('en')

export const setLanguage = (code: LanguageCode, words: Catalogue = {}) => {
  language = code
  catalogue = words
  plurals = new Intl.PluralRules(code)
}

export const currentLanguage = () => language

/**
 * The locale for dates and numbers. English keeps what the call used before
 * there was a choice: a fixed locale, or the browser's for `undefined`.
 */
export const uiLocale = <T extends string | undefined = undefined>(english?: T): T | string =>
  language === 'en' ? (english as T) : language

/** Whether the chosen language has this text. */
export const isTranslated = (text: string) => Object.hasOwn(catalogue, text)

/** The browser's stored choice; English where there is none or no storage. */
export const storedLanguage = (): LanguageCode => {
  try {
    const stored = localStorage.getItem(LANGUAGE_KEY)
    return isLanguage(stored) ? stored : 'en'
  } catch {
    return 'en'
  }
}

const asNumber = (value: unknown): number | null => {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  if (typeof value !== 'string' || !/^\d+([.,]\d+)?$/.test(value.trim())) return null
  return Number(value.trim().replace(',', '.'))
}

const pick = (found: Translation, params: readonly unknown[]): string | undefined => {
  if (typeof found === 'string') return found
  const count = params.map(asNumber).find((value) => value !== null)
  return found[plurals.select(count ?? 0)] ?? found.other
}

/**
 * A text in the chosen language. `{0}`, `{1}` are the values, in the order of
 * the English text; a translation may move, repeat or leave them out.
 * `{0:t}` looks the value up too: "beer" in "How this {0} is kept".
 *
 * An English word with two meanings says which after `##`: `tx('Close##alike')`
 * shows "Close" and is another entry than the "Close" of a button.
 */
export const tx = (text: string, params: readonly unknown[] = []): string => {
  const found = isTranslated(text) ? pick(catalogue[text]!, params) : undefined
  return (found ?? text.replace(/##.*$/, '')).replace(/\{(\d+)(:t)?\}/g, (whole, index: string, look?: string) => {
    if (Number(index) >= params.length) return whole
    const value = params[Number(index)]
    if (value === null || value === undefined) return ''
    return look ? tx(String(value)) : String(value)
  })
}

/**
 * Loads the chosen language in the page's <head>, before the app's own code.
 *
 * It waits for the file on purpose. A label in a constant is looked up once,
 * when its module is first read, so a catalogue that came later would leave
 * half of the app in English. English asks for nothing. Without the file (an
 * update gone wrong, no connection) the app is simply English.
 */
export const LANGUAGE_BOOT_SCRIPT = `(function(){try{var c=localStorage.getItem(${JSON.stringify(
  LANGUAGE_KEY
)});if(${JSON.stringify(
  LANGUAGES.map((known) => known.code).filter((code) => code !== 'en')
)}.indexOf(c)<0)return;var r=new XMLHttpRequest();r.open('GET','/locales/'+c+'.json',false);r.send();if(r.status!==200)return;window.__hoppybrewLanguage={code:c,words:JSON.parse(r.responseText)};document.documentElement.lang=c}catch(e){}})()`

declare global {
  interface Window {
    __hoppybrewLanguage?: { code: LanguageCode; words: Catalogue }
  }
}

if (typeof window !== 'undefined' && window.__hoppybrewLanguage) {
  setLanguage(window.__hoppybrewLanguage.code, window.__hoppybrewLanguage.words)
}
