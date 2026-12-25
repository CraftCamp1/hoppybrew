import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync } from 'node:fs'
import { compileTemplate } from 'vue/compiler-sfc'
import { translateExpression, translateTemplates } from '@/i18n/templates'
import { LANGUAGES, type Catalogue } from '@/lib/translate'
import { OPTIONAL, collectTexts } from '@/scripts/translations.mjs'

const code = (source: string) =>
  compileTemplate({
    source, filename: 'x.vue', id: 'x',
    compilerOptions: { nodeTransforms: [translateTemplates as never], prefixIdentifiers: true },
  }).code

describe('texts in templates', () => {
  it('looks up a text with its values as one text', () => {
    expect(code('<p>Kept for {{ days }} days</p>')).toContain('_ctx.$tx("Kept for {0} days", [_ctx.days])')
  })

  it('looks up titles and placeholders, and leaves other attributes', () => {
    const out = code('<input placeholder="Search recipes" name="Search box" class="big box">')
    expect(out).toContain('_ctx.$tx("Search recipes")')
    expect(out).toContain('"Search box"')
    expect(out).toContain('"big box"')
  })

  it('looks up what an expression shows, never what it compares', () => {
    expect(translateExpression("kind === 'beer' ? 'Good beer' : name", () => {})).toBe(
      'kind === \'beer\' ? $tx("Good beer") : name'
    )
    expect(code('<p>{{ recipe.name }}</p>')).not.toContain('$tx')
  })

  it('keeps the space beside a link', () => {
    expect(code('<p>See <a>the guide</a> first</p>')).toContain('_ctx.$tx("See") + \' \'')
  })

  it('leaves code, translate="no" and an option that sends its own text', () => {
    expect(code('<div><code>tilt plus one</code><b translate="no">Hoppy Brew</b><option>Boil</option></div>')).not.toContain('$tx')
  })
})

/** The {0}, {1} of a text. */
const values = (text: string) => new Set([...text.matchAll(/\{(\d+)(?::t)?\}/g)].map((found) => Number(found[1])))

describe.each(readdirSync('public/locales'))('%s', (file) => {
  const catalogue: Catalogue = JSON.parse(readFileSync(`public/locales/${file}`, 'utf8'))
  const texts = collectTexts()

  it('is a language the app offers', () => {
    expect(LANGUAGES.map((language) => `${language.code}.json`)).toContain(file)
  })

  it('translates only texts the app still has', () => {
    expect(Object.keys(catalogue).filter((text) => !texts.has(text) && !OPTIONAL.has(text))).toEqual([])
  })

  it('uses no value the text does not have, and leaves nothing empty', () => {
    const wrong = Object.entries(catalogue).filter(([text, translation]) => {
      const forms = typeof translation === 'string' ? [translation] : Object.values(translation)
      return !forms.length || forms.some((form) => !form.trim() || [...values(form)].some((value) => !values(text).has(value)))
    })
    expect(wrong).toEqual([])
  })

  it('has every plural form of the language', () => {
    const needed = new Intl.PluralRules(file.replace('.json', '')).resolvedOptions().pluralCategories
    const short = Object.entries(catalogue).filter(
      ([, translation]) => typeof translation !== 'string' && !translation.other && needed.some((form) => !translation[form])
    )
    expect(short).toEqual([])
  })
})

/** Words of the polite form, and "you did" with a gender in it. */
const FORMAL: Record<string, RegExp> = {
  sk: /(?<!\p{L})(vy|vás|vám|vami|váš\p{L}*|vaš\p{L}*|ste|môžete|chcete|máte|pridajte|vyberte|zadajte|skúste)(?!\p{L})/iu,
  cs: /(?<!\p{L})(vy|vás|vám|vámi|váš|vaš\p{L}*|jste|můžete|chcete|máte|přidejte|vyberte|zadejte|zkuste)(?!\p{L})|(?<!\p{L})\p{L}+[lv]a? (jsi|sis|ses)(?!\p{L})/iu,
}

it.each(Object.entries(FORMAL))('speaks %s brewer to brewer: informal', (code, formal) => {
  const catalogue: Catalogue = JSON.parse(readFileSync(`public/locales/${code}.json`, 'utf8'))
  const texts = Object.values(catalogue).flatMap((text) => (typeof text === 'string' ? [text] : Object.values(text)))
  expect(texts.filter((text) => formal.test(text))).toEqual([])
})
