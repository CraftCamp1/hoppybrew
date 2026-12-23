/**
 * How the flavours change after packaging: every made-up beer at every stop of
 * the slider, the kinds of beer, the words, and what a batch says about its
 * storage. The rules are in docs/expected-flavours.md.
 */
import { describe, expect, it } from 'vitest'
import { BEERS, BITTER, DRY_CIDER, DRY_STOUT, HAZY_IPA, HEFEWEIZEN, KETTLE_SOUR, MILK_STOUT, PALE_ALE, PILSNER, SWEET_CIDER, TRIPEL } from '../fixtures/expectedFlavourBeers'
import { flavourByKey } from '@/lib/flavours'
import { LAST_DAY, ageForecast, batchAge, batchTastings, compareTasting, expectedFlavours, strengthLevel, type FlavourInput } from '@/lib/flavours/expected'
import { AGE_STOPS, ageText, bestText, byReason, dayToPosition, firstWeeksText, momentText, positionToDay, tastingPlace, tastingText } from '@/lib/flavours/expected/ageWords'
import { contributionsOf, rehome } from '@/lib/flavours/expected/contributions'
import type { Tasting } from '@/lib/tastings'

const FRIDGE = { celsius: 4 }
const ROOM = { celsius: 20 }
const BOTTLES = { celsius: 20, bottles: true }
const DAYS = AGE_STOPS.map((stop) => stop.day)
const every = Object.entries(BEERS) as [string, FlavourInput][]

const strengthAt = (input: FlavourInput, storage: { celsius: number; bottles?: boolean }, day: number) =>
  Object.fromEntries(ageForecast(input, storage).at(day).expected.map(({ key, strength }) => [key, strength]))
const keys = (notes: readonly { key: string }[]) => notes.map((note) => note.key)

describe('every beer at every stop', () => {
  it.each(every)('%s is on the first day what the recipe says', (_, input) => {
    for (const storage of [FRIDGE, ROOM, BOTTLES]) {
      const first = ageForecast(input, storage).at(0)
      expect(first.expected).toEqual(expectedFlavours(input).expected)
      expect([...first.faded, ...first.grown, ...first.risks]).toEqual([])
    }
  })

  it.each(every)('%s never has a fault among the expected flavours', (_, input) => {
    for (const storage of [FRIDGE, ROOM, BOTTLES, { celsius: 35, bottles: true }]) {
      for (const day of DAYS) {
        const { expected, young, risks } = ageForecast(input, storage).at(day)
        expect(expected.filter(({ key }) => flavourByKey(key)?.verdict === 'fault')).toEqual([])
        for (const note of [...young, ...risks]) {
          expect(flavourByKey(note.key), note.key).not.toBeNull()
          expect(keys(expected)).not.toContain(note.key)
        }
      }
    }
  })

  it.each(every)('%s: age alone makes nothing strong, and warm is never slower than cold', (_, input) => {
    const fresh = strengthAt(input, FRIDGE, 0)
    for (const day of DAYS) {
      const [cold, warm] = [ageForecast(input, FRIDGE).at(day), ageForecast(input, ROOM).at(day)]
      for (const { key, strength } of warm.expected) if (strength === 'strong') expect(fresh[key], `${key} on day ${day}`).toBe('strong')
      expect(keys(warm.risks)).toEqual(expect.arrayContaining(keys(cold.risks)))
      expect(warm.faded.length).toBeGreaterThanOrEqual(cold.faded.length)
    }
  })

  it.each(every)('%s: what is said about a flavour is a sentence without its full stop', (_, input) => {
    const { faded, grown, young, risks } = ageForecast(input, BOTTLES).at(LAST_DAY)
    for (const { reason } of [...faded, ...grown, ...young, ...risks]) expect(reason).toMatch(/^[A-Z].*[^.]$/)
  })
})

describe('a very hoppy beer', () => {
  it('keeps its smell for two months in a fridge', () => {
    expect(strengthAt(HAZY_IPA, FRIDGE, 60)).toMatchObject({ tropical: 'strong', grapefruit: 'strong' })
    expect(strengthAt(HAZY_IPA, FRIDGE, 90)).toMatchObject({ tropical: 'clear', grapefruit: 'clear' })
    expect(ageForecast(HAZY_IPA, FRIDGE).at(90).risks).toEqual([])
  })

  it('loses it in a month in a room, and all of it in six', () => {
    const forecast = ageForecast(HAZY_IPA, ROOM)
    expect(strengthAt(HAZY_IPA, ROOM, 30)).toMatchObject({ tropical: 'clear', grapefruit: 'clear' })
    expect(keys(forecast.at(30).risks)).toEqual(['cardboard'])
    const old = forecast.at(LAST_DAY)
    expect(keys(old.expected)).not.toContain('tropical')
    expect(old.faded[0]).toEqual({ key: 'tropical', reason: 'The smell of hops goes first' })
    // The oats do not go anywhere.
    expect(keys(old.expected)).toEqual(expect.arrayContaining(['silky', 'porridge']))
  })

  it('does not last longer for having twice the dry hops', () => {
    const double = { ...HAZY_IPA, hops: [...HAZY_IPA.hops, ...HAZY_IPA.hops] }
    expect(strengthAt(double, ROOM, 60).tropical).toBe('clear')
  })
})

describe('the kind of beer and its best time', () => {
  it.each([
    ['a hazy IPA', HAZY_IPA, 'hoppy', [14, 60], [14, 30]],
    ['a hefeweizen', HEFEWEIZEN, 'wheat', [14, 90], [14, 60]],
    ['a pilsner', PILSNER, 'other', [21, 120], [21, 60]],
    ['a dry stout', DRY_STOUT, 'malty', [30, 180], [30, 90]],
    ['a tripel', TRIPEL, 'strong', [60, null], [60, null]],
    ['a kettle sour', KETTLE_SOUR, 'sour', [21, null], [21, 180]],
    ['a cider', DRY_CIDER, 'cider', [30, null], [30, 180]],
  ] as const)('%s', (_, input, kind, cold, warm) => {
    const forecast = ageForecast(input, FRIDGE)
    expect(forecast.kind).toBe(kind)
    expect([forecast.best.from, forecast.best.to]).toEqual(cold)
    const { best } = ageForecast(input, ROOM)
    expect([best.from, best.to]).toEqual(warm)
  })

  it('starts later in bottles, which make their own bubbles', () => {
    expect(ageForecast(HAZY_IPA, BOTTLES).best).toEqual({ from: 21, to: 30 })
    expect(ageForecast(TRIPEL, BOTTLES).best.from).toBe(60)
  })
})

describe('what may be there', () => {
  it('a young beer may have raw yeast and green apple, and loses both', () => {
    expect(keys(ageForecast(PALE_ALE, FRIDGE).at(14).young)).toEqual(['yeasty', 'green-apple'])
    expect(ageForecast(PALE_ALE, FRIDGE).at(30).young).toEqual([])
    // Yeast belongs in a wheat beer, and apple in a cider.
    expect(keys(ageForecast(HEFEWEIZEN, FRIDGE).at(14).young)).toEqual(['green-apple'])
    expect(keys(ageForecast(DRY_CIDER, FRIDGE).at(14).young)).toEqual(['yeasty'])
  })

  it('a strong beer needs longer to get soft', () => {
    expect(keys(ageForecast(TRIPEL, FRIDGE).at(30).young)).toEqual(['hot-alcohol'])
    expect(ageForecast(TRIPEL, FRIDGE).at(60).young).toEqual([])
  })

  it('an old one may have cardboard, or sherry when it is strong or a cider', () => {
    const at = (input: FlavourInput) => keys(ageForecast(input, ROOM).at(90).risks)
    expect(at(PILSNER)).toEqual(['cardboard'])
    expect(at(TRIPEL)).toEqual(['sherry'])
    expect(at(SWEET_CIDER)).toEqual(['sherry'])
    // Dark malt and acid hide it, or hold it back, for a while.
    expect(keys(ageForecast(DRY_STOUT, ROOM).at(60).risks)).toEqual([])
    expect(keys(ageForecast(KETTLE_SOUR, ROOM).at(60).risks)).toEqual([])
  })

  it('the yeast in a bottle holds air back, and breaks down in the end', () => {
    expect(keys(ageForecast(PILSNER, ROOM).at(45).risks)).toEqual(['cardboard'])
    expect(keys(ageForecast(PILSNER, BOTTLES).at(45).risks)).toEqual([])
    expect(keys(ageForecast(PILSNER, BOTTLES).at(LAST_DAY).risks)).toEqual(['cardboard', 'meaty'])
    expect(keys(ageForecast(PILSNER, { celsius: 4, bottles: true }).at(LAST_DAY).risks)).not.toContain('meaty')
  })
})

describe('what grows', () => {
  it('toffee in a pale beer, dried fruit in a dark or strong one, cooked apple in a cider, nothing in a sour', () => {
    const at = (input: FlavourInput) => keys(ageForecast(input, ROOM).at(LAST_DAY).grown)
    expect(at(BITTER)).toEqual(['caramel'])
    expect(at(MILK_STOUT)).toEqual(['raisin'])
    expect(at(TRIPEL)).toEqual(['caramel', 'raisin'])
    expect(at(DRY_CIDER)).toEqual(['baked-apple'])
    expect(at(KETTLE_SOUR)).toEqual([])
  })

  it('and what fades is weaker than it was', () => {
    for (const [, input] of every) {
      const forecast = ageForecast(input, ROOM)
      const [fresh, old] = [strengthAt(input, ROOM, 0), strengthAt(input, ROOM, LAST_DAY)]
      for (const key of keys(forecast.at(LAST_DAY).faded)) expect(strengthLevel(old[key] ?? null)).toBeLessThan(strengthLevel(fresh[key]))
    }
  })

  it('days outside the slider count as its ends', () => {
    const forecast = ageForecast(HAZY_IPA, ROOM)
    expect(forecast.at(-3)).toEqual(forecast.at(0))
    expect(forecast.at(900)).toEqual(forecast.at(LAST_DAY))
  })
})

describe('in words', () => {
  it('a day has a place on the slider and comes back from it', () => {
    expect(DAYS.map(dayToPosition)).toEqual([0, 20, 40, 60, 80, 100])
    for (let day = 0; day <= LAST_DAY; day++) expect(positionToDay(dayToPosition(day))).toBe(day)
    expect([positionToDay(-5), positionToDay(300), dayToPosition(400)]).toEqual([0, LAST_DAY, 100])
  })

  it('an age is rougher the older it is', () => {
    expect([1, 10, 14, 30, 45, 75, 100, 180].map(ageText)).toEqual(['1 day', '10 days', '2 weeks', '1 month', 'about 6 weeks', 'about 3 months', 'about 3 months', '6 months'])
    expect(momentText(10, 10)).toBe('Today, 10 days after packaging')
    expect(momentText(30, 10)).toBe('1 month after packaging')
    expect(momentText(45, null)).toBe('About 6 weeks after packaging')
    expect(momentText(0, 0)).toBe('Today, the day it was packaged')
    expect(momentText(0, 10)).toBe('The day it was packaged')
  })

  it('the best time, and what the first weeks do', () => {
    expect(bestText('wheat', { from: 14, to: 90 })).toBe('A wheat beer like this is best from about 2 weeks to about 3 months after packaging.')
    expect(bestText('cider', { from: 30, to: null })).toBe('A cider like this is best from about 1 month after packaging, and keeps for more than 6 months.')
    expect(firstWeeksText('other', 5)).toBe('In the first weeks the bubbles build up and the beer gets clearer.')
    expect(firstWeeksText('cider', 5)).toContain('the cider gets clearer')
    expect(firstWeeksText('cider', 5)).not.toContain('bubbles')
    expect(firstWeeksText('wheat', 5)).not.toContain('clear')
    expect(firstWeeksText('other', 21)).toBeNull()
  })

  it('one reason is said once', () => {
    expect(byReason([{ key: 'a', reason: 'x' }, { key: 'b', reason: 'y' }, { key: 'c', reason: 'x' }])).toEqual([{ reason: 'x', keys: ['a', 'c'] }, { reason: 'y', keys: ['b'] }])
  })
})

describe('the age of a batch', () => {
  const now = new Date(2026, 11, 23, 9)
  it('counts from the day it was packaged, and takes the temperature that is known best', () => {
    const batch = { packaging_date: '2026-12-13', conditioning_start_date: '2026-12-01', conditioning_temp_c: 3, package_type: 'kegs' }
    expect(batchAge(batch, null, now)).toEqual({ today: 10, celsius: 3, source: 'batch', bottles: false })
    expect(batchAge(batch, 6.5, now)).toMatchObject({ celsius: 6.5, source: 'reading' })
    expect(batchAge(batch, 0, now)).toMatchObject({ celsius: 0, source: 'reading' })
    expect(batchAge({ conditioning_start_date: '2026-12-21T00:00:00' }, null, now)).toMatchObject({ today: 2 })
  })

  it('assumes a fridge for a keg and a room for bottles when nobody wrote it down', () => {
    expect(batchAge({ packaging_date: '2026-12-13' }, null, now)).toMatchObject({ celsius: 4, source: 'assumed', bottles: false })
    expect(batchAge({ packaging_date: '2026-12-13', package_type: 'bottles' }, null, now)).toMatchObject({ celsius: 20, source: 'assumed', bottles: true })
  })

  it('has none before packaging, and none below zero', () => {
    expect(batchAge({}, null, now)).toBeNull()
    expect(batchAge({ packaging_date: 'soon' }, null, now)).toBeNull()
    expect(batchAge({ packaging_date: '2026-12-30' }, null, now)?.today).toBe(0)
  })
})

describe('an ingredient in the wrong list', () => {
  const none: FlavourInput = { beverageType: 'beer', litres: 20, og: 1.05, fermentables: [], hops: [], yeasts: [], additions: [] }
  const found = (input: FlavourInput) => expectedFlavours(input).expected.map(({ key }) => key)

  it('is looked up in the other lists before it is called unknown', () => {
    const milk = { ...none, hops: [{ name: 'Lactose (Milk Sugar)', grams: 500, use: 'Boil', minutes: 10 }] }
    expect(found(milk)).toEqual(expect.arrayContaining(['silky']))
    expect(expectedFlavours(milk).unknown).toEqual([])

    const citra = { ...none, additions: [{ name: 'Citra', type: 'Other', use: 'Dry Hop', grams: 100, minutes: 4 }] }
    expect(found(citra)).toContain('grapefruit')
    const coffee = { ...none, hops: [{ name: 'Coffee beans', grams: 200, use: 'Dry Hop', minutes: 1 }] }
    expect(found(coffee)).toContain('coffee')
    const wheat = { ...none, additions: [{ name: 'Wheat malt', type: 'Other', grams: 2000 }] }
    expect(expectedFlavours(wheat)).toMatchObject({ unknown: [] })
    expect(found(wheat)).toContain('fresh-bread')
  })

  it('and stays where it is when only a part of the name fits, or its own list knows it', () => {
    expect(contributionsOf({ ...none, hops: [{ name: 'Cherry Moon', grams: 50, use: 'Dry Hop' }] }).unknown).toEqual(['Cherry Moon'])
    for (const [, input] of every) expect(rehome(input)).toEqual(input)
  })

  it('takes "coffe" for coffee', () => {
    expect(found({ ...none, additions: [{ name: 'Cold brew coffe', type: 'Flavor', grams: 200 }] })).toContain('coffee')
  })
})

describe('a tasting on its own day', () => {
  const batch = { packaging_date: '2026-10-01', taste_flavours: ['tropical'] }
  const tasting = (id: number, tasted_at: string | null, flavours: Tasting['flavours'] = [{ key: 'tropical', strength: 3 }]): Tasting => ({ id, tasted_at, rating: null, notes: null, flavours })

  it('counts its days from packaging, and leaves out one that names no flavour', () => {
    const list = batchTastings(batch, [tasting(5, '2027-06-01T00:00:00Z'), tasting(4, '2026-10-31T19:30:00'), tasting(3, '2026-10-20T00:00:00Z', []), tasting(2, '2026-09-28T00:00:00Z'), tasting(1, null)])
    expect(list.map(({ id, day }) => [id, day])).toEqual([[5, 243], [4, 30], [2, -3], [1, null]])
    expect(list.map(tastingPlace)).toEqual([LAST_DAY, 30, 0, 0])
    expect(list[1].flavours).toEqual([{ key: 'tropical', strength: 'strong' }])
    const [late, normal, early, undated] = list.map(tastingText)
    expect(late).toMatch(/2027\. Compared with 6 months, as far as this forecast goes\.$/)
    expect(normal).toMatch(/^Tasted .*2026, compared with what was expected then\.$/)
    expect(early).toMatch(/2026, before it was packaged\. Compared with the day it was packaged\.$/)
    expect(undated).toBe('Tasted on an unknown day, compared with the day it was packaged.')
  })

  it('is the copy in the batch, without a day, when the tastings are not known', () => {
    expect(batchTastings(batch)).toEqual([{ id: null, tasted_at: null, day: null, flavours: [{ key: 'tropical', strength: null }] }])
    expect(batchTastings({})).toEqual([])
    expect(batchTastings(batch, [])).toEqual([])
    // Not packaged: nothing to count from.
    expect(batchTastings({}, [tasting(1, '2026-10-20T00:00:00Z')])[0].day).toBeNull()
  })

  it('is held against the beer of that day', () => {
    const forecast = ageForecast(HAZY_IPA, ROOM)
    const tasted = [{ key: 'tropical' }, { key: 'butter' }]
    expect(keys(compareTasting(forecast.at(30).expected, tasted).found)).toEqual(['tropical'])
    expect(keys(compareTasting(forecast.at(LAST_DAY).expected, tasted).surprises)).toEqual(['tropical', 'butter'])
  })
})
