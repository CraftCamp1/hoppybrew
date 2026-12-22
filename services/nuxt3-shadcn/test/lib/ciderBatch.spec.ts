/**
 * What a cider batch gets from the helpers the batch pages share with a beer
 * (docs/beverage-types.md): the schedule's default tasks, the carbonation
 * guide, the measured results and the must's doses. Each one is also held to
 * what it gave a beer before it knew about a second drink.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { computed, h, ref } from 'vue'
import { mount } from '@vue/test-utils'

import { BATCH_SEED_TASKS, batchSeedTaskBodies } from '@/composables/batchSchedule'
import { efficiencyRows, type BrewLosses } from '@/composables/brewVolumes'
import { useBatchStylePicker } from '@/composables/useBatchStylePicker'
import { provideBeverageType, useBeverageNoun } from '@/composables/useBeverageNoun'
import {
  beverageHasPlanningCard,
  beverageNoun,
  beverageSteps,
  isWortBased,
} from '@/lib/beverageTypes'
import { guideSentence, suggestedTarget } from '@/lib/carbonationGuide'
import {
  MUST_TREATMENTS,
  batchMustRows,
  isMustUse,
  mustLitres,
  suggestedTreatmentGrams,
} from '@/lib/must'

describe('the default schedule', () => {
  const titles = (type?: string | null) =>
    batchSeedTaskBodies('2026-12-22', 0, [], type).map((task) => task.title)

  it('is unchanged for a beer, and for a batch with no type', () => {
    const beer = BATCH_SEED_TASKS.filter((task) => task.milestone_type !== 'dry_hop').map((task) => task.title)
    expect(titles('beer')).toEqual(beer)
    expect(titles(null)).toEqual(beer)
    expect(titles()).toEqual(beer)
    expect(beer).toContain('Water Collection')
    expect(beer).toContain('Brew Day')
  })

  it('has no water to collect for a cider, and a must day for the brew day', () => {
    const cider = batchSeedTaskBodies('2026-12-22', 3, [], 'cider')
    expect(cider.map((task) => task.title)).not.toContain('Water Collection')
    expect(cider.map((task) => task.title)).not.toContain('Brew Day')
    const mustDay = cider.find((task) => task.title === 'Must Day')!
    // Still the day the calendar and the dashboard read as the batch's day.
    expect(mustDay).toMatchObject({ is_milestone: true, milestone_type: 'brew_day', scheduled_date: '2026-12-22' })
    // Numbered on from the tasks already there, with no gap where a task was left out.
    expect(cider.map((task) => task.sort_order)).toEqual(cider.map((_, at) => 3 + at))
  })
})

describe('what the drink is called and made of', () => {
  it('reads a beer for anything that is not a known second drink', () => {
    for (const type of ['beer', null, undefined, '', 'sake']) {
      expect(beverageNoun(type)).toBe('beer')
      expect(isWortBased(type)).toBe(true)
      expect(beverageHasPlanningCard(type, 'hops')).toBe(true)
    }
    expect(beverageNoun('cider')).toBe('cider')
    expect(isWortBased('cider')).toBe(false)
  })

  it('gives a cider no water, hops, mash, boil or equipment card', () => {
    for (const card of ['waterVolumes', 'hops', 'waterProfile', 'waterAdditions', 'mashProfile', 'boilSchedule', 'equipment'] as const) {
      expect(beverageHasPlanningCard('cider', card), card).toBe(false)
    }
    for (const card of ['style', 'fermentables', 'miscs', 'yeast', 'fermentationProfile'] as const) {
      expect(beverageHasPlanningCard('cider', card), card).toBe(true)
    }
  })

  it("lists the Must phase's steps, the treatment optional with a day's wait", () => {
    expect(beverageSteps('cider', 'brewing').map((step) => [step.key, step.label, step.optional ?? false, step.waitHours ?? null])).toEqual([
      ['prepare_must', 'Prepare must', false, null],
      ['treat_must', 'Treat must', true, 24],
      ['pitch', 'Pitch yeast', false, null],
      ['cleaning', 'Cleaning', false, null],
    ])
  })

  it('hands the noun down from the page that provides the type', () => {
    const Reader = {
      setup() {
        const { noun, Noun } = useBeverageNoun()
        return () => h('p', `${Noun.value} / this ${noun.value}`)
      },
    }
    const page = (type: string | null) =>
      mount({
        setup() {
          provideBeverageType(() => type)
          return () => h(Reader)
        },
      })

    expect(page('cider').text()).toBe('Cider / this cider')
    expect(page('beer').text()).toBe('Beer / this beer')
    expect(page(null).text()).toBe('Beer / this beer')
    // Outside a batch page: what every sentence said before.
    expect(mount(Reader).text()).toBe('Beer / this beer')
  })
})

describe('the carbonation guide', () => {
  it("does not read a cider's style name as a beer family", () => {
    const stout = { style_name: 'Sweet Stout' }
    const beer = suggestedTarget({ target_co2_volumes: null, recipe: stout, beverage_type: 'beer' } as never)
    expect(beer.source).toBe('style')
    expect(beer.family).not.toBeNull()

    const cider = suggestedTarget({ target_co2_volumes: null, recipe: stout, beverage_type: 'cider' } as never)
    expect(cider.source).toBe('default')
    expect(cider.family).toBeNull()
  })

  it("keeps a cider's own recorded target", () => {
    const cider = suggestedTarget({ target_co2_volumes: 2.8, recipe: null, beverage_type: 'cider' } as never)
    expect(cider).toMatchObject({ volumes: 2.8, source: 'batch', family: null })
  })

  it('names the drink in its sentence, a beer when not told', () => {
    expect(guideSentence('0 psi', 0, '20 °C')).toContain('the beer already holds')
    expect(guideSentence('0 psi', 0, '20 °C', 'cider')).toContain('the cider already holds')
  })
})

describe('the measured results', () => {
  const figure = { status: 'ok', value: 72, planned: 70, basis: 'og_kettle' }

  it('has no efficiency row for a drink with no mash', () => {
    const cider = { mash_efficiency: null, brewhouse_efficiency: null } as unknown as BrewLosses
    expect(efficiencyRows(cider)).toEqual([])
  })

  it('keeps both rows for a beer', () => {
    const beer = { mash_efficiency: figure, brewhouse_efficiency: figure } as unknown as BrewLosses
    expect(efficiencyRows(beer).map((row) => row.key)).toEqual(['mash', 'brewhouse'])
  })
})

describe("the must's doses", () => {
  const juice = (amount: number) => ({ name: 'Juice', amount, amount_is_weight: false })

  it('reads the litres from what was measured, else the juice, else the batch size', () => {
    const rows = [juice(17), juice(3), { name: 'Sugar', amount: 0.5, amount_is_weight: true }]
    expect(mustLitres({ fermenter_volume_l: 20.5, batch_size: 23, inventory_fermentables: rows })).toBe(20.5)
    expect(mustLitres({ fermenter_volume_l: null, batch_size: 23, inventory_fermentables: rows })).toBe(20)
    expect(mustLitres({ batch_size: 23, inventory_fermentables: [] })).toBe(23)
    expect(mustLitres({ inventory_fermentables: 'not rows' })).toBeNull()
    expect(mustLitres(null)).toBeNull()
    expect(batchMustRows({ inventory_fermentables: rows })).toHaveLength(3)
    expect(batchMustRows(undefined)).toEqual([])
  })

  it('suggests a tenth of a gram per litre, and nothing without a volume', () => {
    const [campden, pectic] = MUST_TREATMENTS
    expect(campden.name).toBe('Campden (potassium metabisulphite, E224)')
    expect(pectic.name).toBe('Pectic enzyme')
    expect(suggestedTreatmentGrams(campden, 20.5)).toBe(2.1)
    expect(suggestedTreatmentGrams(campden, 10)).toBe(1)
    expect(suggestedTreatmentGrams(campden, null)).toBeNull()
    expect(suggestedTreatmentGrams(campden, 0)).toBeNull()
    expect(campden.match.test('Campden tablets')).toBe(true)
    expect(campden.match.test('Potassium metabisulfite')).toBe(true)
    expect(pectic.match.test('Pectinase')).toBe(true)
    expect(campden.match.test('Yeast nutrient')).toBe(false)
  })

  it("knows an additive for the must by its use, however it is cased", () => {
    expect(isMustUse('Must')).toBe(true)
    expect(isMustUse(' must ')).toBe(true)
    expect(isMustUse('Bottling')).toBe(false)
    expect(isMustUse(null)).toBe(false)
  })
})

describe('the planning style picker', () => {
  const CIDERS = [
    { id: 91, name: 'New World Cider', guideline_source_id: 1, abv_min: 5, abv_max: 8 },
    { id: 92, name: 'English Cider', guideline_source_id: 1, abv_min: 6, abv_max: 9 },
  ]
  const answer = (body: unknown) => ({ ok: true, json: async () => body }) as unknown as Response

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  const picker = (type: string | null) => {
    const asked: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      asked.push(url)
      return answer(url.includes('style-guideline-sources') ? [{ id: 1, name: 'BJCP', is_active: true }] : CIDERS)
    }))
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const p = useBatchStylePicker(
      ref({ recipe: { style: 'English Cider' } }),
      computed(() => ({ abv: 7, ibu: 0, og: 1.06, fg: 1.0, color: 0 })),
      () => {},
      (path) => `/api${path}`,
      () => type
    )
    return { p, asked }
  }

  it('asks for the styles of a cider batch only, and offers them all', async () => {
    localStorage.clear()
    const { p, asked } = picker('cider')
    await p.fetchStyles()

    expect(asked.filter((url) => url.includes('/beer-styles'))).toEqual(['/api/beer-styles?limit=1000&beverage_type=cider'])
    expect(p.allStyles.value.map((style) => style.name).sort()).toEqual(['English Cider', 'New World Cider'])
    expect(p.selectedStyle.value?.id).toBe(92)
  })

  it('asks as before for a beer batch', async () => {
    localStorage.clear()
    const { p, asked } = picker('beer')
    await p.fetchStyles()

    expect(asked.filter((url) => url.includes('/beer-styles'))).toEqual(['/api/beer-styles?limit=1000'])
  })
})
