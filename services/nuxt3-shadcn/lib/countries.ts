/** Countries by their two-letter codes, named in the app's language by the browser. */
import { currentLanguage } from '@/lib/translate'

/** Where a shop or a brewer can be: Europe, and the other countries that brew a lot at home. */
const COUNTRY_CODES = [
  'AT', 'AU', 'BE', 'BG', 'CA', 'CH', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FO', 'FR', 'GB', 'GR', 'HR', 'HU', 'IE',
  'IS', 'IT', 'LT', 'LU', 'LV', 'MT', 'NL', 'NO', 'NZ', 'PL', 'PT', 'RO', 'SE', 'SI', 'SK', 'US',
] as const

/** "Slovakia"; the code itself when the browser does not know it. */
export function countryName(code: string): string {
  try {
    return new Intl.DisplayNames([currentLanguage()], { type: 'region' }).of(code.toUpperCase()) ?? code
  } catch {
    return code
  }
}

export const countryFlag = (code: string): string =>
  String.fromCodePoint(...[...code.toUpperCase()].map((letter) => 127397 + letter.charCodeAt(0)))

/** Every country for a select, by name. `also` are codes that must be in it. */
export function countryOptions(...also: (string | null | undefined)[]): { value: string; label: string }[] {
  const codes = new Set<string>([...COUNTRY_CODES, ...also.flatMap((code) => (code ? [code.toUpperCase()] : []))])
  return [...codes]
    .map((value) => ({ value, name: countryName(value) }))
    .sort((a, b) => a.name.localeCompare(b.name, currentLanguage()))
    .map(({ value, name }) => ({ value, label: `${countryFlag(value)} ${name}` }))
}
