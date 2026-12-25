/**
 * Which flavours to expect from a recipe: the ingredient lists, the rules for
 * strength, and whole made-up beers held against what a brewer expects of
 * them (docs/expected-flavours.md).
 */
import { describe, expect, it } from 'vitest'
import * as beers from '../fixtures/expectedFlavourBeers'
import { flavourByKey, searchText } from '@/lib/flavours'
import { batchFlavourInput, compareTasting, expectedFlavours, recipeFlavourInput, tastedFlavours, type FlavourInput } from '@/lib/flavours/expected'
import { ADDITIONS } from '@/lib/flavours/expected/additions'
import { contributionsOf, hopSurvival } from '@/lib/flavours/expected/contributions'
import { FERMENTABLES, colourInName } from '@/lib/flavours/expected/fermentables'
import { additionGrams } from '@/lib/flavours/expected/fromRecord'
import { HOPS } from '@/lib/flavours/expected/hops'
import { firstMatch, longestMatch } from '@/lib/flavours/expected/match'
import { strengthOf, summarise } from '@/lib/flavours/expected/strength'
import { YEAST_FAMILIES } from '@/lib/flavours/expected/yeasts'

const strengths = (input: FlavourInput) => Object.fromEntries(expectedFlavours(input).expected.map(({ key, strength }) => [key, strength]))
const empty: FlavourInput = { beverageType: 'beer', litres: 20, fermentables: [], hops: [], yeasts: [], additions: [] }

describe('the ingredient lists', () => {
  const lists = { HOPS, FERMENTABLES, YEAST_FAMILIES, ADDITIONS }

  it('name only flavours of the wheel, and never a fault', () => {
    for (const [list, entries] of Object.entries(lists)) {
      for (const entry of entries) {
        const more = 'whenWarm' in entry && entry.whenWarm ? entry.whenWarm.gives : {}
        for (const key of typeof entry.gives === 'string' ? [] : Object.keys({ ...entry.gives, ...more })) {
          const flavour = flavourByKey(key)
          expect(flavour, `${list}: ${entry.aliases[0]} gives ${key}`).not.toBeNull()
          expect(flavour?.verdict, `${list}: ${entry.aliases[0]} gives ${key}`).not.toBe('fault')
        }
      }
    }
  })

  it('have aliases in plain letters, each once', () => {
    for (const [list, entries] of Object.entries(lists)) {
      const aliases = entries.flatMap((entry) => [...entry.aliases])
      for (const alias of aliases) expect(alias, list).toBe(searchText(alias))
      expect(aliases.filter((alias, i) => aliases.indexOf(alias) !== i), list).toEqual([])
    }
  })

  it('have no alias that an entry above it takes', () => {
    const taken = Object.entries({ FERMENTABLES, YEAST_FAMILIES, ADDITIONS }).flatMap(([list, entries]) => {
      const rows: readonly { aliases: readonly string[] }[] = entries
      return rows.flatMap((entry) => entry.aliases.filter((alias) => firstMatch(rows, alias) !== entry).map((alias) => `${list}: ${alias}`))
    })
    expect(taken).toEqual([])
  })

  it('cover the common hops', () => {
    expect(HOPS.length).toBeGreaterThan(120)
    for (const { gives, aliases } of HOPS) expect(Object.keys(gives).length, aliases[0]).toBeGreaterThan(0)
  })

  it('know everything a new install has in its library', () => {
    // The names of services/backend/seeds/starter_library_data.py.
    const fermentables = ['Pilsner malt', 'Pale ale malt', 'English pale ale malt', 'Vienna malt', 'Munich malt, light', 'Munich malt, dark', 'Wheat malt', 'Rye malt', 'Crystal malt 20L (50 EBC)', 'Crystal malt 40L (105 EBC)', 'Crystal malt 60L (160 EBC)', 'Crystal malt 120L (320 EBC)', 'Dextrin malt', 'Chocolate malt', 'Debittered black malt', 'Roasted barley', 'Flaked oats', 'Flaked wheat', 'Flaked maize', 'Table sugar (sucrose)', 'Dextrose (corn sugar)', 'Lactose', 'Dry malt extract, light', 'Liquid malt extract, light', 'Honey']
    const hops = ['Saaz', 'Hallertauer Mittelfrüh', 'Tettnanger', 'Spalter', 'Perle', 'Hallertauer Magnum', 'Northern Brewer', 'East Kent Goldings', 'Fuggle', 'Challenger', 'Target', 'Cascade', 'Centennial', 'Chinook', 'Columbus', 'Willamette', 'Styrian Golding (Savinjski)', 'Nugget', 'Sterling', 'Mount Hood']
    const yeasts = ['Clean American ale', 'English ale', 'German lager', 'Kölsch / altbier', 'Belgian ale', 'Witbier', 'Hefeweizen', 'Saison', 'Kveik', 'Wine / cider']
    const additions = ['Kettle finings (Irish moss / carrageenan)', 'Gypsum (calcium sulfate)', 'Calcium chloride', 'Lactic acid (80 %)', 'Yeast nutrient', 'Campden tablet', 'Campden (potassium metabisulphite, E224)', 'Potassium sorbate (E202)', 'Pectic enzyme', 'Yeast nutrient (for juice)', 'Acid blend', 'Wine tannin']
    const { unknown } = expectedFlavours({
      ...empty,
      fermentables: fermentables.map((name) => ({ name, amount: 1, type: 'Grain' })),
      hops: hops.map((name) => ({ name, grams: 10, use: 'Boil', minutes: 10 })),
      yeasts: yeasts.map((name) => ({ name })),
      additions: additions.map((name) => ({ name, grams: 5 })),
    })
    expect(unknown).toEqual([])
  })
})

describe('finding an ingredient by name', () => {
  it.each([
    ['Citra 2020', 'citra'],
    ['Yakima Chief CITRA® (US) - pellets', 'citra'],
    ['Hallertau Blanc', 'hallertau blanc'],
    ['Hallertauer Mittelfrüh', 'hallertau mittelfruh'],
    ['HALLERTAU', 'hallertau mittelfruh'],
    ['Brewer’s Gold', 'brewer s gold'],
    ['CTZ', 'columbus'],
    ['Styrian Goldings', 'styrian golding'],
    ['NZ Cascade', 'cascade'],
  ])('finds the hop in "%s"', (name, alias) => {
    expect(longestMatch(HOPS, name)?.aliases[0]).toBe(alias)
  })

  it.each([
    ['Mozzarella hop'], ['Unobtainium'], [''],
  ])('does not guess at "%s"', (name) => {
    expect(longestMatch(HOPS, name)).toBeNull()
  })

  it.each([
    ['Caramel Pils', 'carapils'],
    ['Pale chocolate malt', 'pale chocolate'],
    ['Smoked wheat malt', 'smoked'],
    ['Carafa Special II', 'carafa special'],
    ['Château Cara Blond', 'crystal'],
    ['Oats, Flaked', 'oat'],
    ['Candi Sugar, Dark', 'd 180'],
    ['Weyermann CaraMunich II', 'crystal'],
    ['Honey malt', 'honey malt'],
  ])('finds the malt in "%s"', (name, alias) => {
    expect(firstMatch(FERMENTABLES, name)?.aliases[0]).toBe(alias)
  })

  it('reads a colour out of a name', () => {
    expect(colourInName('Crystal malt 60L (160 EBC)')).toBeCloseTo(81, 0)
    expect(colourInName('Caramel 120L')).toBeCloseTo(161.8, 0)
    expect(colourInName('Crystal malt')).toBeNull()
  })

  it.each([
    [{ name: 'SafAle US-05' }, 'us 05'],
    [{ name: 'Weihenstephan', productId: '3068' }, 'hefeweizen'],
    [{ name: 'American Wheat' }, 'us 05'],
    [{ name: 'Belgian Saison' }, 'saison'],
    [{ name: 'English Cider Yeast', productId: 'WLP775' }, '71b'],
    [{ name: 'SafLager W-34/70' }, 'lager'],
  ])('finds the family of %j', (row, alias) => {
    expect(firstMatch(YEAST_FAMILIES, Object.values(row).join(' '))?.aliases[0]).toBe(alias)
  })
})

describe('strength', () => {
  it('has three words, each from about three times the one before', () => {
    expect([0.5, 0.6, 1.9, 2, 5.9, 6, 50].map(strengthOf)).toEqual([null, 'hint', 'hint', 'clear', 'clear', 'strong', 'strong'])
  })

  it('adds several sources of one flavour, and gives the biggest as the first reason', () => {
    const part = (amount: number, reason: string) => ({ key: 'pine', amount, reason, origin: 'hop-aroma' as const })
    expect(summarise([part(0.1, 'crumbs'), part(1, 'one'), part(1.4, 'two')])).toEqual([{ key: 'pine', strength: 'clear', reasons: ['two', 'one'] }])
    // Each on its own is only a hint, and two traces are still nothing.
    expect(summarise([part(1, 'one')])[0].strength).toBe('hint')
    expect(summarise([part(0.2, 'one'), part(0.2, 'two')])).toEqual([])
  })

  it('keeps less of a hop the longer it boils', () => {
    const at = (minutes: number | null, use = 'Boil') => hopSurvival({ name: 'x', grams: 1, use, minutes })
    expect(at(0)).toBeGreaterThan(at(5))
    expect(at(5)).toBeGreaterThan(at(20))
    // About half is gone after ten minutes.
    expect(at(10) / at(0)).toBeCloseTo(0.51, 2)
    expect(at(60)).toBe(0)
    expect(at(null)).toBe(0)
    expect(at(4, 'Dry Hop')).toBe(1)
    expect(at(60, 'Dry Hop')).toBe(1)
    expect(at(20, 'Whirlpool')).toBe(0.6)
  })

  it('goes by grams in a litre, not grams', () => {
    const hop = [{ name: 'Simcoe', grams: 40, use: 'Boil', minutes: 5 }]
    expect(strengths({ ...empty, hops: hop }).pine).toBe('clear')
    expect(strengths({ ...empty, litres: 100, hops: hop }).pine).toBeUndefined()
  })

  it('does not make a huge dry hop endlessly stronger, and counts concentrated pellets double', () => {
    const amount = (grams: number, name = 'Simcoe') => contributionsOf({ ...empty, hops: [{ name, grams, use: 'Dry Hop' }] }).list.find(({ key }) => key === 'pine')?.amount
    expect(amount(400)).toBe(amount(160))
    expect(amount(40, 'Simcoe Cryo')).toBe(amount(80))
    expect(amount(40, 'Simcoe CO2 extract')).toBeUndefined()
  })

  it('weighs bitterness against the gravity', () => {
    const bitter = (ibu: number | null, og: number) => strengths({ ...empty, ibu, og }).bitter
    expect(bitter(40, 1.05)).toBe('strong')
    expect(bitter(40, 1.1)).toBe('clear')
    expect(bitter(22, 1.028)).toBe('hint')
    expect(bitter(5, 1.036)).toBeUndefined()
    expect(bitter(null, 1.05)).toBeUndefined()
  })

  it('lets the temperature move a wheat beer between banana and clove', () => {
    const at = (fermentationTemperature: number) => strengths({ ...beers.HEFEWEIZEN, fermentationTemperature })
    expect(at(16)).toMatchObject({ clove: 'strong', banana: 'hint' })
    expect(at(23)).toMatchObject({ banana: 'strong', clove: 'hint' })
    expect(expectedFlavours({ ...beers.HEFEWEIZEN, fermentationTemperature: 23 }).expected[0].reasons[0]).toBe('Weihenstephan Weizen makes it. A warm fermentation gives more of it')
  })

  it('tastes of caramel or raisin by the colour of the malt', () => {
    const crystal = (colour: number) => strengths({ ...empty, og: 1.05, fermentables: [{ name: 'Pale malt', amount: 9, type: 'Grain', colour: 3 }, { name: 'Crystal malt', amount: 1, type: 'Grain', colour }] })
    expect(crystal(60)).toMatchObject({ caramel: 'clear' })
    expect(crystal(60).raisin).toBeUndefined()
    expect(crystal(160)).toMatchObject({ raisin: 'clear', caramel: 'clear' })
  })
})

describe('an ingredient HoppyBrew does not know', () => {
  it('gives nothing and is named once', () => {
    const result = expectedFlavours({
      ...empty,
      fermentables: [{ name: 'Moon dust', amount: 2, type: 'Adjunct', colour: 4 }],
      hops: [{ name: 'Experimental 123', grams: 50, use: 'Dry Hop' }, { name: 'Experimental 123', grams: 50, use: 'Boil', minutes: 60 }],
      yeasts: [{ name: 'Grandmother’s crock' }],
      additions: [{ name: 'Dragon scales', type: 'Spice', grams: 5 }],
    })
    expect(result).toEqual({ expected: [], notExpected: [], cleanYeast: null, unknown: ['Experimental 123', 'Moon dust', 'Grandmother’s crock', 'Dragon scales'] })
  })

  it('is judged by its colour when it is a malt, and says so', () => {
    const { expected, unknown } = expectedFlavours({ ...empty, og: 1.05, fermentables: [{ name: 'Valley Gold', amount: 4, type: 'Grain', colour: 2.5 }, { name: 'Night Shift', amount: 0.4, type: 'Grain', colour: 500 }] })
    expect(unknown).toEqual([])
    expect(expected[0]).toEqual({ key: 'coffee', strength: 'clear', reasons: ['Night Shift, some of the grain, judged by its colour'] })
  })

  it('says nothing about a clean yeast when an unknown one is in there too', () => {
    expect(expectedFlavours({ ...empty, yeasts: [{ name: 'US-05' }] })).toMatchObject({ notExpected: ['banana', 'clove'], cleanYeast: 'US-05' })
    expect(expectedFlavours({ ...empty, yeasts: [{ name: 'US-05' }, { name: 'Mystery' }] }).notExpected).toEqual([])
  })
})

describe('whole beers', () => {
  it('a hoppy pale ale', () => {
    const result = expectedFlavours(beers.PALE_ALE)
    const is = strengths(beers.PALE_ALE)
    expect(is).toMatchObject({ grapefruit: 'strong', tropical: 'strong', lemon: 'clear', pine: 'clear', bitter: 'strong', caramel: 'clear', 'fresh-bread': 'hint', biscuit: 'hint' })
    expect(result.notExpected).toEqual(['banana', 'clove'])
    expect(is.banana ?? is.clove).toBeUndefined()
    expect(result.unknown).toEqual([])
    expect(result.expected.find(({ key }) => key === 'tropical')?.reasons).toEqual(['Citra 2020, a lot of it, added in the last minutes of the boil'])
  })

  it.each([
    ['a hefeweizen', beers.HEFEWEIZEN, { banana: 'clear', clove: 'clear', 'fresh-bread': 'clear', bitter: 'hint' }, ['coffee', 'caramel', 'grapefruit', 'pine']],
    ['a dry stout', beers.DRY_STOUT, { coffee: 'strong', bitter: 'clear', crisp: 'clear', 'burnt-toast': 'hint' }, ['sticky-sweet', 'tropical', 'banana', 'caramel']],
    ['a tripel', beers.TRIPEL, { pepper: 'clear', 'ripe-apple': 'clear', warming: 'clear', banana: 'hint', clove: 'hint', orange: 'hint' }, ['coffee', 'caramel', 'tropical', 'sticky-sweet']],
    ['a pilsner', beers.PILSNER, { herbs: 'clear', flowers: 'clear', bitter: 'clear', crisp: 'clear', cracker: 'hint' }, ['banana', 'clove', 'caramel', 'tropical', 'ripe-apple']],
    ['a kettle sour', beers.KETTLE_SOUR, { tart: 'strong', crisp: 'clear' }, ['bitter', 'farmyard', 'banana', 'caramel']],
    ['a dry cider', beers.DRY_CIDER, { crisp: 'strong', 'sharp-apple': 'clear', 'fresh-apple': 'hint' }, ['sticky-sweet', 'bitter', 'fresh-bread', 'caramel']],
    ['a sweetened cider', beers.SWEET_CIDER, { 'fresh-apple': 'strong', 'sticky-sweet': 'clear', 'sharp-apple': 'hint' }, ['crisp', 'bitter', 'fresh-bread']],
    ['a hazy IPA', beers.HAZY_IPA, { tropical: 'strong', berries: 'strong', silky: 'clear', bitter: 'clear' }, ['coffee', 'banana', 'crisp']],
    ['a witbier', beers.WITBIER, { coriander: 'clear', orange: 'clear', silky: 'clear', clove: 'clear' }, ['caramel', 'coffee', 'grapefruit']],
    ['a dubbel', beers.DUBBEL, { raisin: 'strong', caramel: 'clear', 'ripe-apple': 'clear', warming: 'hint' }, ['grapefruit', 'coffee']],
    ['a bitter', beers.BITTER, { bitter: 'clear', caramel: 'hint', biscuit: 'hint', 'ripe-apple': 'hint' }, ['tropical', 'coffee', 'banana']],
    ['a milk stout', beers.MILK_STOUT, { chocolate: 'strong', coffee: 'clear', 'sticky-sweet': 'clear', silky: 'clear', full: 'clear' }, ['crisp', 'grapefruit']],
    ['a Munich dunkel', beers.MUNICH_DUNKEL, { toast: 'clear', 'fresh-bread': 'clear', bitter: 'hint' }, ['burnt-toast', 'banana', 'grapefruit']],
  ])('%s', (_name, input, wanted, absent) => {
    const is = strengths(input as FlavourInput)
    expect(is).toMatchObject(wanted)
    for (const key of absent) expect(is[key], key).toBeUndefined()
    expect(expectedFlavours(input as FlavourInput).unknown).toEqual([])
  })
})

describe('cider', () => {
  it('is sweet from a sweetener the yeast leaves, whatever the gravity says', () => {
    const sweetened = (name: string, amount: number, fg: number) => strengths({ ...beers.DRY_CIDER, fg, fermentables: [...beers.DRY_CIDER.fermentables, { name, amount, type: 'Sugar' }] })
    expect(sweetened('Xylitol', 0.8, 1.014)).toMatchObject({ 'sticky-sweet': 'clear' })
    expect(sweetened('Xylitol', 0.8, 1.014).crisp).toBeUndefined()
    // Erythritol weighs more in the gravity than it sweetens.
    expect(sweetened('Erythritol', 0.8, 1.014)).toMatchObject({ 'sticky-sweet': 'hint' })
  })

  it('counts juice that went in after the last gravity', () => {
    const batch = {
      beverage_type: 'cider', batch_size: 20, measured_og: 1.048, measured_fg: 0.998, finishing: { gravity_after: null },
      inventory_fermentables: [{ name: 'Apple juice', type: 'Juice', amount: 20, amount_is_weight: false }, { name: 'Apple juice', type: 'Juice', amount: 8, amount_is_weight: false, stage: 'Back-sweeten' }],
    }
    expect(strengths(batchFlavourInput(batch))).toMatchObject({ 'sticky-sweet': 'clear', 'fresh-apple': 'strong' })
  })

  it('knows perry, cider apples, tannin and fruit', () => {
    const juice = (name: string, amount = 20) => ({ name, amount, type: 'Juice', litres: true })
    expect(strengths({ ...beers.DRY_CIDER, fermentables: [juice('Pear juice')] })).toMatchObject({ perry: 'strong' })
    expect(strengths({ ...beers.DRY_CIDER, fermentables: [juice('Dabinett bittersweet apple juice')] })).toMatchObject({ 'apple-skin': 'clear' })
    const fruited = expectedFlavours({ ...beers.DRY_CIDER, fermentables: [juice('Apple juice', 18), juice('Raspberry juice', 2)], additions: [{ name: 'Wine tannin', grams: 6 }] })
    expect(Object.fromEntries(fruited.expected.map(({ key, strength }) => [key, strength]))).toMatchObject({ 'red-fruit': 'clear', 'apple-skin': 'clear' })
    expect(fruited.unknown).toEqual([])
  })
})

describe('reading a record', () => {
  it('reads an addition’s amount with its unit, and in kilograms when that is what it must be', () => {
    expect(additionGrams({ name: 'Coriander', amount: 14 })).toBe(14)
    expect(additionGrams({ name: 'Coriander', amount: 14, display_amount: '0.5 oz' })).toBeCloseTo(14.2, 1)
    expect(additionGrams({ name: 'Coriander', amount: 0.014 })).toBeCloseTo(14)
    expect(additionGrams({ name: 'Vanilla bean', amount: 2, display_amount: '2 each' })).toBe(6)
    expect(additionGrams({ name: 'Coriander', amount: 2, display_amount: '2 each' })).toBeNull()
    expect(additionGrams({ name: 'Coriander', amount: null })).toBeNull()
  })

  it('says so when the recipe does not say how much', () => {
    expect(expectedFlavours({ ...empty, additions: [{ name: 'Coriander seed', type: 'Spice', grams: null }] }).expected).toEqual([
      { key: 'coriander', strength: 'hint', reasons: ['Coriander seed. The recipe does not say how much, so this counts as a little'] },
    ])
  })

  it('goes by the estimates of a recipe nobody typed figures over', () => {
    const recipe = { og: null, fg: null, abv: null, est_og: 1.074, est_fg: 1.015, est_abv: 7.8, ibu: 34 }
    expect(batchFlavourInput({ batch_size: 25, recipe })).toMatchObject({ og: 1.074, fg: 1.015, abv: 7.8, ibu: 34 })
  })

  it('takes what was measured in a batch before what was planned', () => {
    const batch = {
      beverage_type: 'beer', batch_size: 20, fermenter_volume_l: 18, measured_og: 1.06, measured_fg: null, recipe: { og: 1.05, fg: 1.01, abv: 5, ibu: 30 },
      as_brewed: { basis: 'fermenter', figures: [{ key: 'ibu', value: 34 }, { key: 'fg', value: null }] },
      inventory_hops: [{ name: 'Citra', amount: 50, use: 'Dry Hop', time: 4 }], inventory_yeasts: null,
    }
    expect(batchFlavourInput(batch, 19)).toMatchObject({ litres: 18, og: 1.06, fg: 1.01, ibu: 34, abv: 5, fermentationTemperature: 19, yeasts: [], hops: [{ name: 'Citra', grams: 50, minutes: 4 }] })
  })

  it('reads a recipe, and survives an empty one', () => {
    expect(recipeFlavourInput({ batch_size: 20, est_og: 1.05, og: 0, primary_temp: 18, miscs: [{ name: 'Coriander', amount: 10 }] })).toMatchObject({ og: 1.05, fermentationTemperature: 18, additions: [{ grams: 10 }] })
    expect(expectedFlavours(recipeFlavourInput({}))).toEqual({ expected: [], notExpected: [], cleanYeast: null, unknown: [] })
    expect(expectedFlavours(batchFlavourInput({}))).toEqual({ expected: [], notExpected: [], cleanYeast: null, unknown: [] })
  })
})

describe('what was tasted', () => {
  it('is the latest tasting, with how strong each flavour was', () => {
    const batch = { taste_flavours: ['butter'] }
    const flavours = [{ key: 'pine', strength: 1 as const }, { key: 'orange', strength: 3 as const }, { key: 'clove', strength: null }]
    expect(tastedFlavours(batch, { flavours })).toEqual([
      { key: 'pine', strength: 'hint' },
      { key: 'orange', strength: 'strong' },
      { key: 'clove', strength: null },
    ])
    // No tasting, or one without flavours: nothing, whatever an old copy says.
    expect(tastedFlavours(batch, null)).toEqual([])
    expect(tastedFlavours(batch, { flavours: [] })).toEqual([])
  })

  it('is the batch’s own copy while the tastings are not known', () => {
    expect(tastedFlavours({ taste_flavours: ['pine', 'pine', 3, 'from-the-future'] })).toEqual([
      { key: 'pine', strength: null },
      { key: 'from-the-future', strength: null },
    ])
    expect(tastedFlavours(null)).toEqual([])
  })

  it('is found, missed or a surprise', () => {
    const { expected } = expectedFlavours(beers.HEFEWEIZEN)
    const { found, missed, surprises } = compareTasting(expected, [{ key: 'clove' }, { key: 'butter', strength: 'hint' }])
    expect(found.map(({ key }) => key)).toEqual(['clove'])
    expect(missed.map(({ key }) => key)).toContain('banana')
    expect(found.length + missed.length).toBe(expected.length)
    expect(surprises).toEqual([{ key: 'butter', strength: 'hint' }])
  })
})
