/** The style chart's pure parts (composables/styleChart.ts, styleChartColour). */
import { describe, expect, it } from 'vitest'
import { styleChartColour } from '@/composables/beerStyleColour'
import {
  chartGroups, chartMarkers, chartScales, chartStyles, onScale, ownStyleRecipes, recipeFigures, recipesByStyle, sharedStyleLinks, sharedStyleRecipes,
  styleIbuRange, styleRange, uniqueStyles, type StyleRecipe,
} from '@/composables/styleChart'
import type { BeerStyle } from '@/types/beer-style'
import type { Recipe } from '@/types/recipe'
import { LIST } from '../utils/sharedRecipes'

const BA = 8
const BJCP = 2
const CIDER = 9
const style = (id: number, name: string, source: number, more: Partial<BeerStyle> = {}): BeerStyle => ({
  id, name, guideline_source_id: source, beverage_type: 'beer', abv_min: 5, abv_max: 7, ibu_min: 40, ibu_max: 60, color_min_srm: 5, color_max_srm: 9, ...more,
})
const recipe = (key: string, styleName: string, more: Partial<StyleRecipe> = {}): StyleRecipe => ({
  key, name: key, mine: true, to: `/recipes/${key}`, abv: 6, ibu: 50, beverageType: 'beer', styleId: null, styleName, ...more,
})
const names = (styles: BeerStyle[]) => styles.map((each) => each.name)

describe('a range', () => {
  it('is drawn as given', () => {
    expect(styleRange(5.5, 7.5)).toEqual({ from: 5.5, to: 7.5, text: '5.5–7.5' })
    expect(styleRange(0, 0)).toEqual({ from: 0, to: 0, text: '0' })
  })
  it('is open where the guideline leaves it open', () => {
    expect(styleRange(null, 10)).toEqual({ from: 0, to: 10, text: 'up to 10' })
    expect(styleRange(8, null)).toEqual({ from: 8, to: null, text: '8 and up' })
  })
  it('is missing when there is none, or when it ends below its start', () => {
    expect(styleRange(null, undefined)).toBeNull()
    expect(styleRange(72, 1)).toBeNull()
  })
  it('of bitterness does not exist for a cider, whatever the row holds', () => {
    expect(styleIbuRange(style(1, 'Common Cider', CIDER, { beverage_type: 'cider' }))).toBeNull()
  })
})

describe('the colour of a bar', () => {
  it('is the middle of the style’s own', () => {
    expect(styleChartColour({ color_min_srm: 2, color_max_srm: 4 })).toBe('#FFCA5A')
    expect(styleChartColour({ color_min_srm: 40, color_max_srm: null })).toBe('#36080A')
  })
  it('is none for no colour and for "any colour", not brown', () => {
    expect(styleChartColour({})).toBeNull()
    expect(styleChartColour({ color_min_srm: 1, color_max_srm: 100 })).toBeNull()
    expect(styleChartColour({ color_min_srm: 2, color_max_srm: null })).toBeNull()
  })
})

describe('which styles are drawn', () => {
  const all = [
    style(1, 'American IPA', BJCP), style(2, 'American-Style India Pale Ale', BA), style(3, 'Oatmeal Stout', BA), style(4, 'Dark Mild', BJCP, { abv_min: undefined, abv_max: undefined, ibu_min: undefined, ibu_max: undefined }),
    style(5, 'Common Cider', CIDER, { beverage_type: 'cider' }),
  ]
  it('is one guideline for each drink while no source is chosen', () => {
    expect(names(chartStyles(all, all, false))).toEqual(['American-Style India Pale Ale', 'Oatmeal Stout', 'Common Cider'])
  })
  it('is everything the filters leave once a source is chosen', () => {
    expect(names(chartStyles([all[0]!, all[3]!], all, true))).toEqual(['American IPA', 'Dark Mild'])
  })
  it('falls back to another guideline when only that one has a hit', () => {
    expect(names(chartStyles([all[3]!], all, false))).toEqual(['Dark Mild'])
  })
  it('is each style once for "Find by taste"', () => {
    expect(names(uniqueStyles(all))).toEqual(['American-Style India Pale Ale', 'Common Cider', 'Dark Mild', 'Oatmeal Stout'])
  })
})

describe('recipes', () => {
  it('are read from both lists, with a missing figure left out', () => {
    const [mine, empty] = ownStyleRecipes([
      { id: '7', name: 'Mine', style_id: 3, abv: 5.2, ibu: 0 },
      { id: '8', name: 'Empty', style: 'Saison', abv: 0 },
      { id: '9', name: 'No style' },
    ] as Recipe[])
    expect(mine).toMatchObject({ key: 'mine-7', to: '/recipes/7', abv: 5.2, ibu: 0, styleId: 3 })
    expect(empty).toMatchObject({ abv: null, ibu: null, styleName: 'Saison' })
    const shared = sharedStyleRecipes(LIST().items)
    expect(shared.map((each) => each.to)).toEqual(['/library/recipes/backyard-pale-ale', '/library/recipes/orchard-gate'])
    expect(shared.map(recipeFigures)).toEqual(['5 %, 30 IBU', '7.1 %'])
    expect(sharedStyleLinks(shared)[1]).toEqual({ style: 'Common Cider', count: 1, to: { path: '/library/recipes', query: { style: 'Common Cider' } } })
  })

  const rows = [style(1, 'American IPA', BJCP), style(2, 'Imperial Stout', BJCP), style(3, 'English IPA', BJCP)]
  const placed = (each: StyleRecipe, styles = rows) => [...recipesByStyle(styles, [each]).keys()]

  it('go to the style they are linked to, else to the same style of another guideline', () => {
    expect(placed(recipe('a', 'whatever', { styleId: 3 }))).toEqual([3])
    expect(placed(recipe('b', 'American-Style India Pale Ale', { styleId: 77 }))).toEqual([1])
  })
  it('go to the wider style only when their own is not there', () => {
    const narrow = recipe('c', 'American-Style Imperial Stout')
    expect(placed(narrow)).toEqual([2])
    expect(placed(narrow, [...rows, style(4, 'American-Style Imperial Stout', BA)])).toEqual([4])
  })
  it('go nowhere without a sure match, nor to another drink', () => {
    expect(placed(recipe('d', 'Kveik Ale'))).toEqual([])
    expect(placed(recipe('e', 'American IPA', { beverageType: 'cider' }))).toEqual([])
  })
})

describe('scales and marks', () => {
  it('holds every range, and no recipe moves it', () => {
    const scales = chartScales([style(1, 'Eisbock', BA, { abv_max: 14.3 }), style(2, 'Broken', BA, { ibu_min: 720, ibu_max: 1 })])
    expect(scales.abv.ticks).toEqual([0, 4, 8, 12, 16])
    expect(scales.ibu.ticks).toEqual([0, 25, 50, 75, 100])
    expect(onScale(8, scales.abv)).toBe(50)
    const [mark] = chartMarkers([recipe('x', 'IPA', { ibu: 180 })], 'ibu', scales.ibu)
    expect(mark).toMatchObject({ at: 100, value: 180, beyond: true })
  })
  it('spreads near neighbours over the lanes, and skips a recipe without the figure', () => {
    const scale = { max: 16, ticks: [0, 4, 8, 12, 16] }
    const marks = chartMarkers([6.2, 6, 6.1, 12, null].map((abv, i) => recipe(`r${i}`, 'IPA', { abv })), 'abv', scale)
    expect(marks.map((mark) => mark.value)).toEqual([6, 6.1, 6.2, 12])
    expect(marks.map((mark) => mark.lane)).toEqual([-1, 1, 0, -1])
  })
})

describe('the groups', () => {
  it('are families in order, with number-less styles apart unless a recipe shows them', () => {
    const none = { abv_min: undefined, abv_max: undefined, ibu_min: undefined, ibu_max: undefined }
    const styles = [style(1, 'Oatmeal Stout', BA), style(2, 'American IPA', BA), style(3, 'Coffee Beer', BA, none), style(4, 'Field Beer', BA, none)]
    const groups = chartGroups(styles, [recipe('a', 'Field Beer')])
    expect(groups.map((group) => group.family.key)).toEqual(['ipa', 'stout', 'flavoured'])
    expect(names(groups[2]!.rows.map((row) => row.style))).toEqual(['Field Beer'])
    expect(names(groups[2]!.withoutNumbers)).toEqual(['Coffee Beer'])
  })
})
