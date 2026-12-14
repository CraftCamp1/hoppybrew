/**
 * The BeerXML import page lists every recipe in a well-formed file, whatever
 * optional elements it leaves out (#499).
 *
 * The page read each field as `getElementsByTagName(TAG)[0].textContent`; a
 * FERMENTABLE without NOTES -- optional in BeerXML 1.0 -- threw inside the
 * FileReader callback and the list stayed on "No recipe found.". The style's
 * ABV_MIN, ABV_MAX, NOTES and PROFILE, also optional, were read the same way.
 *
 * The main fixture is a real BeerXML 1.0 recipe with only the required
 * elements, shared with the backend's import test.
 */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { parseBeerXmlPreview } from '@/components/BeerXML/beerxmlPreview'
import XMLBeerCard from '@/components/XMLBeerCard.vue'
import ImportXML from '@/pages/ImportXML.vue'

const here = dirname(fileURLToPath(import.meta.url))
const REQUIRED_ONLY = readFileSync(
  join(here, '..', '..', '..', 'backend', 'tests', 'fixtures', 'beerxml_required_only.xml'),
  'utf8'
)

/** The e2e suite's recipe (#492), with and without its fermentable's NOTES. */
const e2eRecipe = (notes: boolean) => `<?xml version="1.0" encoding="UTF-8"?>
<RECIPES>
  <RECIPE>
    <NAME>E2E No Notes Import</NAME>
    <VERSION>1</VERSION>
    <TYPE>All Grain</TYPE>
    <BREWER>E2E Importer</BREWER>
    <BATCH_SIZE>19.0</BATCH_SIZE>
    <HOPS><HOP><NAME>Cascade</NAME><VERSION>1</VERSION><ALPHA>7.5</ALPHA>
      <AMOUNT>0.050</AMOUNT><USE>Boil</USE><TIME>60.0</TIME></HOP></HOPS>
    <FERMENTABLES><FERMENTABLE><NAME>Pale Malt</NAME><VERSION>1</VERSION>
      <TYPE>Grain</TYPE><AMOUNT>5.0</AMOUNT><YIELD>80.0</YIELD><COLOR>4.0</COLOR>
      ${notes ? '<NOTES>Base malt</NOTES>' : ''}
    </FERMENTABLE></FERMENTABLES>
    <MISCS/>
    <YEASTS><YEAST><NAME>US-05</NAME><VERSION>1</VERSION><TYPE>Ale</TYPE>
      <FORM>Dry</FORM><AMOUNT>0.011</AMOUNT></YEAST></YEASTS>
  </RECIPE>
</RECIPES>`

describe('parseBeerXmlPreview', () => {
  it('lists a recipe that carries only the required elements', () => {
    const [recipe, ...rest] = parseBeerXmlPreview(REQUIRED_ONLY)

    expect(rest).toEqual([])
    expect(recipe).toMatchObject({
      xmlIndex: 0,
      name: 'Required Only Bitter',
      type: 'All Grain',
      brewer: 'Fixture',
      batchSize: '20.0',
    })
    // Each record type, with its optional fields read as ''.
    expect(recipe.fermentable).toEqual([
      { name: 'Maris Otter', type: 'Grain', amount: '3.2', color: '3.0', notes: '' },
    ])
    expect(recipe.hop).toEqual([
      { name: 'East Kent Goldings', alpha: '5.0', amount: '0.030', use: 'Boil', time: '60.0', form: '' },
    ])
    expect(recipe.yeasts).toEqual([
      { name: 'London Ale', type: 'Ale', form: 'Liquid', laboratory: '', productId: '' },
    ])
    expect(recipe.misc).toEqual([
      { name: 'Protafloc', type: 'Fining', use: 'Boil', amount: '0.001', time: '15.0' },
    ])
    expect(recipe.waters).toEqual([{ name: 'Soft Tap', amount: '30.0', ph: '', notes: '' }])
    expect(recipe.mashSteps).toEqual([
      {
        name: 'Saccharification',
        type: 'Temperature',
        stepTemp: '66.0',
        stepTime: '60.0',
        rampTime: '',
        endTemp: '',
      },
    ])
    expect(recipe.styles).toEqual([
      {
        name: 'Ordinary Bitter',
        OG: '1.030 - 1.039',
        FG: '1.007 - 1.011',
        IBU: '25 - 35',
        color: '8 - 14',
        ABV: '',
        notes: '',
        profile: '',
      },
    ])
  })

  it('lists the e2e recipe with and without its fermentable NOTES', () => {
    const [withNotes] = parseBeerXmlPreview(e2eRecipe(true))
    const [withoutNotes] = parseBeerXmlPreview(e2eRecipe(false))

    expect(withNotes.fermentable[0].notes).toBe('Base malt')
    expect(withoutNotes.name).toBe('E2E No Notes Import')
    expect(withoutNotes.fermentable[0]).toMatchObject({ name: 'Pale Malt', notes: '' })
    // An empty <MISCS/> and a missing STYLE are no records, not an error.
    expect(withoutNotes.misc).toEqual([])
    expect(withoutNotes.styles).toEqual([])
  })

  it('reads optional elements when they are there', () => {
    const xml = REQUIRED_ONLY.replace(
      '<COLOR>3.0</COLOR>',
      '<COLOR>3.0</COLOR><NOTES>Floor malted</NOTES>'
    )
      .replace('<TIME>60.0</TIME>\n      </HOP>', '<TIME>60.0</TIME><FORM>Leaf</FORM></HOP>')
      .replace('<COLOR_MAX>14</COLOR_MAX>', '<COLOR_MAX>14</COLOR_MAX><ABV_MIN>3.2</ABV_MIN><NOTES>Session</NOTES>')
      .replace('<MAGNESIUM>3.0</MAGNESIUM>', '<MAGNESIUM>3.0</MAGNESIUM><PH>7.2</PH>')

    const [recipe] = parseBeerXmlPreview(xml)

    expect(recipe.fermentable[0].notes).toBe('Floor malted')
    expect(recipe.hop[0].form).toBe('Leaf')
    // Only one end of the range given: that end, not "3.2 - ".
    expect(recipe.styles[0].ABV).toBe('3.2')
    expect(recipe.styles[0].notes).toBe('Session')
    expect(recipe.waters[0].ph).toBe('7.2')
  })

  it("takes the recipe's own NAME and TYPE even when they come after the ingredients", () => {
    const xml = `<RECIPES><RECIPE>
      <HOPS><HOP><NAME>Saaz</NAME><TYPE>Aroma</TYPE></HOP></HOPS>
      <NAME>Late Name Pils</NAME>
      <TYPE>All Grain</TYPE>
    </RECIPE></RECIPES>`

    const [recipe] = parseBeerXmlPreview(xml)

    expect(recipe.name).toBe('Late Name Pils')
    expect(recipe.type).toBe('All Grain')
    expect(recipe.hop[0].name).toBe('Saaz')
  })

  it('gives an empty list, not an exception, for a file with no recipe', () => {
    expect(parseBeerXmlPreview('<INVENTORY><ITEM>x</ITEM></INVENTORY>')).toEqual([])
    expect(parseBeerXmlPreview('not xml at all')).toEqual([])
  })
})

describe('ImportXML page', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('lists and previews a recipe whose fermentable has no NOTES', async () => {
    const wrapper = mount(ImportXML, {
      global: {
        components: { XMLBeerCard },
        stubs: { Button: { template: '<button><slot /></button>' }, NuxtLink: true, Icon: true },
      },
    })
    expect(wrapper.text()).toContain('No recipe found.')

    const input = wrapper.get('input[type="file"]')
    const file = new File([e2eRecipe(false)], 'no-notes.xml', { type: 'text/xml' })
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await vi.waitFor(() => expect(wrapper.text()).toContain('E2E No Notes Import'))

    const checkbox = wrapper
      .findAll('label')
      .find((label) => label.text() === 'E2E No Notes Import')!
      .get('input[type="checkbox"]')
    await checkbox.setValue(true)
    await flushPromises()

    const card = wrapper.findComponent(XMLBeerCard)
    expect(card.exists()).toBe(true)
    expect(card.text()).toContain('Pale Malt')
    expect(card.text()).toContain('19.00 L')
  })

  it('previews the required-only recipe, mash and water included', async () => {
    const card = mount(XMLBeerCard, {
      props: { card: parseBeerXmlPreview(REQUIRED_ONLY)[0] },
      global: { stubs: { Icon: true } },
    })

    expect(card.text()).toContain('Maris Otter')
    expect(card.text()).toContain('Saccharification')
    expect(card.text()).toContain('Soft Tap')
  })

  it('shows "-" rather than "NaN L" for a recipe without a batch size', () => {
    const [recipe] = parseBeerXmlPreview(
      '<RECIPES><RECIPE><NAME>No Size</NAME></RECIPE></RECIPES>'
    )
    const card = mount(XMLBeerCard, {
      props: { card: recipe },
      global: { stubs: { Icon: true } },
    })

    expect(card.text()).toContain('Batch Size: -')
    expect(card.text()).not.toContain('NaN')
  })
})
