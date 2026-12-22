/**
 * The grouping of styles by name (lib/styleFamilies.ts).
 *
 * The fixture is every style name of the BJCP 2021 and 2015, Brewers
 * Association 2026, World Beer Cup 2026 and BJCP Cider 2025 lists and of the
 * demo data, under the family it belongs in. It was read through by hand; a
 * changed rule that moves a style shows up here by name.
 */
import { describe, expect, it } from 'vitest'
import { STYLE_FAMILIES, TASTES, styleFamilyOf, styleHasTaste, styleKey, widerStyleKeys } from '@/lib/styleFamilies'
import namesByFamily from '../fixtures/styleNamesByFamily.json'

const NAMES: { name: string; family: string; beverage_type: string }[] = Object.entries(namesByFamily).flatMap(([family, names]) =>
  names.map((name) => ({ name, family, beverage_type: family === 'cider' ? 'cider' : 'beer' }))
)

describe('families', () => {
  it('puts every known style in its family', () => {
    expect(NAMES.length).toBeGreaterThan(340)
    const moved = NAMES.filter((style) => styleFamilyOf(style) !== style.family).map((style) => `${style.name}: ${styleFamilyOf(style)}`)
    expect(moved).toEqual([])
    expect(Object.keys(namesByFamily)).toEqual(STYLE_FAMILIES.map((family) => family.key))
  })

  it('knows a cider by its drink or by its name, and leaves an unknown beer in Other', () => {
    expect(styleFamilyOf({ name: 'Something New', beverage_type: 'cider' })).toBe('cider')
    expect(styleFamilyOf({ name: 'Heirloom Perry' })).toBe('cider')
    expect(styleFamilyOf({ name: 'Something New' })).toBe('other')
    expect(styleFamilyOf({ name: null })).toBe('other')
  })
})

describe('one style under several names', () => {
  it.each([
    ['American IPA', 'American-Style India Pale Ale'],
    ['Hazy IPA', 'Juicy or Hazy India Pale Ale'],
    ['Hazy IPA', 'NEIPA'],
    ['Double IPA', 'American-Style Imperial or Double India Pale Ale'],
    ['Kölsch', 'German-Style Koelsch'],
    ['German Pils', 'German-Style Pilsener'],
    ['Märzen', 'German-Style Maerzen'],
    ['Weissbier', 'South German-Style Hefeweizen'],
    ['Bière de Garde', 'French-Style Biere de Garde'],
    ['Saison', 'Classic French & Belgian-Style Saison'],
    ['Belgian Golden Strong Ale', 'Belgian-Style Strong Blonde Ale'],
    ['Belgian Blond Ale', 'Belgian-Style Blonde Ale'],
    ['Best Bitter', 'Special Bitter or Best Bitter'],
    ['Irish Stout', 'Classic Irish-Style Dry Stout'],
    ['English Porter', 'Brown Porter'],
    ['Czech Premium Pale Lager', 'Czech-Style Pale Lager'],
    ['Fruit Cider', 'Fruited Cider'],
  ])('%s is %s', (one, other) => {
    expect(styleKey(one)).toBe(styleKey(other))
  })

  it.each([
    // Nearly the same words, another beer: 3 to 4 % against 4.6 to 5.1 %.
    ['Czech Pale Lager', 'Czech-Style Pale Lager'],
    ['American IPA', 'English IPA'],
    ['American IPA', 'West Coast-Style India Pale Ale'],
    ['American-Style India Pale Ale', 'American-Style India Pale Lager'],
    ['American Porter', 'Robust Porter'],
    ['Belgian Blond Ale', 'Belgian-Style Strong Blonde Ale'],
    ['Common Cider', 'Common Perry'],
  ])('%s is not %s', (one, other) => {
    expect(styleKey(one)).not.toBe(styleKey(other))
  })

  it('knows the wider style a narrow one is part of', () => {
    expect(widerStyleKeys(styleKey('American-Style Imperial Stout'))).toEqual([styleKey('Imperial Stout')])
    expect(widerStyleKeys(styleKey('American IPA'))).toEqual([])
    expect(styleKey(undefined)).toBe('')
  })
})

describe('tastes', () => {
  const choices = TASTES.flatMap((taste) => taste.choices.map((choice) => ({ path: `${taste.key}/${choice.key}`, choice })))
  const found = (path: string) => {
    const { choice } = choices.find((each) => each.path === path)!
    return NAMES.filter((style) => styleHasTaste(style, choice)).map((style) => style.name)
  }

  it('has one address for each choice, and each leads to a style', () => {
    expect(new Set(choices.map((each) => each.path)).size).toBe(choices.length)
    expect(choices.filter((each) => found(each.path).length === 0).map((each) => each.path)).toEqual([])
  })

  it('leads to what the words say', () => {
    expect(found('hoppy/juicy')).toEqual(expect.arrayContaining(['Hazy IPA', 'Juicy or Hazy Pale Ale']))
    expect(found('hoppy/dry')).toContain('American IPA')
    expect(found('hoppy/dry')).not.toContain('Hazy IPA')
    expect(found('roasty/creamy')).toEqual(expect.arrayContaining(['Oatmeal Stout', 'Sweet Stout']))
    expect(found('roasty/dry')).not.toContain('Imperial Stout')
    expect(found('spicy/peppery')).toContain('Saison')
    expect(found('fruity/banana')).not.toContain('Witbier')
    expect(found('tart/vinous')).toContain('Flanders Red Ale')
  })

  it('finds every cider and perry, and no beer among them', () => {
    const cider = choices.filter((each) => each.path.startsWith('apple/')).flatMap((each) => found(each.path))
    expect(new Set(cider)).toEqual(new Set(namesByFamily.cider))
  })

  it('leaves out only styles whose name says nothing about the taste', () => {
    const reached = new Set(choices.flatMap((each) => found(each.path)))
    const missed = NAMES.filter((style) => !reached.has(style.name) && style.family !== 'other').map((style) => style.name)
    expect(missed.sort()).toEqual([
      'American-Style Malt Liquor', 'Breslau-Style Schoeps', 'Experimental India Pale Ale', 'Honey Beer', 'Other Belgian-Style Ale', 'Specialty Honey Beer',
    ])
  })
})
