/**
 * The ingredient editor for a must (a cider recipe's fermentables):
 * `composables/recipeIngredientEditor.ts` with `IngredientEditorOptions`.
 *
 * A juice is litres with its gravity (typed as SG or Brix) and what its label
 * says; anything else is weighed, with its sugar content and whether yeast
 * ferments it. Without the options the editor is the beer editor it was.
 */
import { describe, expect, it } from 'vitest'

import {
  PLAIN_SUGAR_PERCENT,
  WRITE_SCHEMA,
  emptyIngredientForm,
  ingredientFormFrom,
  ingredientPayload,
  prefillFromLibrary,
  type IngredientEditorOptions,
  type LibraryEntry,
} from '@/composables/recipeIngredientEditor'
import { WRITE_SCHEMA_KEYS } from '@/composables/writePayload'
import { beverageTypeDefinition, suggestedLibraryEntries } from '@/lib/beverageTypes'

const cider = beverageTypeDefinition('cider').ingredients
const MUST: IngredientEditorOptions = {
  must: true,
  fermentableTypes: cider.fermentableTypes,
  miscTypes: cider.miscTypes,
  miscUses: cider.miscUses,
  yeastTypes: cider.yeastTypes,
}

describe('a new row of a must', () => {
  it('starts as a juice, in SG, with nothing ticked', () => {
    const form = emptyIngredientForm('fermentable', MUST)
    expect(form).toMatchObject({
      must: true, type: 'Juice', gravityUnit: 'SG',
      pasteurised: false, hasPreservatives: false, notFermentable: false,
    })
  })

  it('sends a juice as litres with its gravity and its two flags', () => {
    const form = {
      ...emptyIngredientForm('fermentable', MUST),
      name: 'Apple juice', amount: '20', potential: '1.047', pasteurised: true, hasPreservatives: true,
    }
    const body = ingredientPayload('fermentable', form, 'ebc')
    expect(body).toMatchObject({
      name: 'Apple juice',
      type: 'Juice',
      amount: 20,
      amount_is_weight: false,
      potential: 1.047,
      yield_: null,
      color: null,
      pasteurised: true,
      has_preservatives: true,
      not_fermentable: null,
    })
    for (const key of Object.keys(body)) expect(WRITE_SCHEMA_KEYS[WRITE_SCHEMA.fermentable]).toContain(key)
  })

  it('converts a gravity typed in Brix to SG', () => {
    const form = {
      ...emptyIngredientForm('fermentable', MUST),
      name: 'Pressed juice', amount: '10', potential: '12,4', gravityUnit: 'Brix',
    }
    // 12.4 Brix: 258.6 - 10.9064 = 247.6936; 12.4 / 247.6936 = 0.05006
    expect(ingredientPayload('fermentable', form, 'ebc').potential).toBe(1.0501)
  })

  it('sends a juice with no gravity typed as one without a gravity', () => {
    const form = { ...emptyIngredientForm('fermentable', MUST), name: 'Juice', amount: '5', gravityUnit: 'Brix' }
    expect(ingredientPayload('fermentable', form, 'ebc').potential).toBeNull()
  })

  it('sends a sugar by weight with its sugar content, and no juice flags', () => {
    const form = {
      ...emptyIngredientForm('fermentable', MUST),
      name: 'Honey', type: 'Sugar', amount: '1.5', yield: '76',
      // Ticked while the row was still a juice: they do not follow it.
      pasteurised: true, hasPreservatives: true,
    }
    expect(ingredientPayload('fermentable', form, 'ebc')).toMatchObject({
      type: 'Sugar',
      amount: 1.5,
      amount_is_weight: true,
      yield_: 76,
      potential: null,
      pasteurised: null,
      has_preservatives: null,
      not_fermentable: false,
    })
  })

  it('takes a blank sugar content as plain sugar', () => {
    const form = { ...emptyIngredientForm('fermentable', MUST), name: 'Sugar', type: 'Sugar', amount: '0.5' }
    expect(PLAIN_SUGAR_PERCENT).toBe(100)
    expect(ingredientPayload('fermentable', form, 'ebc').yield_).toBe(100)
  })

  it('leaves the strength of a sweetener yeast does not ferment unknown when it is not typed', () => {
    const form = {
      ...emptyIngredientForm('fermentable', MUST),
      name: 'Stevia', type: 'Sugar', amount: '0.005', notFermentable: true,
    }
    expect(ingredientPayload('fermentable', form, 'ebc')).toMatchObject({
      yield_: null, potential: null, not_fermentable: true, amount_is_weight: true,
    })
  })

  it('starts a yeast and an additive on the cider words', () => {
    expect(emptyIngredientForm('yeast', MUST).type).toBe('Wine')
    expect(emptyIngredientForm('misc', MUST).use).toBe('Must')
    // A hop or a misc is not a must row and writes none of its fields.
    const misc = { ...emptyIngredientForm('misc', MUST), name: 'Pectic enzyme', amount: '2' }
    const body = ingredientPayload('misc', misc, 'ebc')
    expect(body).not.toHaveProperty('pasteurised')
    expect(body).toMatchObject({ use: 'Must', amount_is_weight: true })
  })
})

describe('an edited row of a must', () => {
  const STORED_JUICE = {
    id: 3, recipe_id: 42, name: 'Apple juice', type: 'Juice', amount: 20, amount_is_weight: false,
    potential: 1.047, pasteurised: true, has_preservatives: true, not_fermentable: null,
  }

  it('fills the form from the stored juice', () => {
    const form = ingredientFormFrom('fermentable', STORED_JUICE, 'ebc', MUST)
    expect(form).toMatchObject({
      must: true, type: 'Juice', amount: '20', potential: '1.047', gravityUnit: 'SG',
      pasteurised: true, hasPreservatives: true, notFermentable: false,
    })
  })

  it('unticks a flag and keeps the rest', () => {
    const form = ingredientFormFrom('fermentable', STORED_JUICE, 'ebc', MUST)
    const initial = { ...form }
    form.hasPreservatives = false
    const body = ingredientPayload('fermentable', form, 'ebc', STORED_JUICE, initial)
    expect(body).toMatchObject({
      amount: 20, amount_is_weight: false, potential: 1.047, pasteurised: true, has_preservatives: false,
    })
    expect(body).not.toHaveProperty('id')
  })

  it('reads a stored sweetener as one', () => {
    const form = ingredientFormFrom(
      'fermentable',
      { id: 4, name: 'Lactose', type: 'Sugar', amount: 0.3, amount_is_weight: true, yield_: 100, not_fermentable: true },
      'ebc',
      MUST
    )
    expect(form).toMatchObject({ type: 'Sugar', yield: '100', notFermentable: true })
  })
})

describe('the beer editor', () => {
  it('writes no must field, with or without the flags on the form', () => {
    const form = { ...emptyIngredientForm('fermentable'), name: 'Munich', amount: '1' }
    expect(form.must).toBe(false)
    const body = ingredientPayload('fermentable', form, 'ebc')
    expect(body.type).toBe('Grain')
    for (const key of ['amount_is_weight', 'pasteurised', 'has_preservatives']) {
      expect(body, key).not.toHaveProperty(key)
    }
  })

  it('keeps the juice columns of a row it did not put there', () => {
    // A stored row is sent back with what the schema declares, untouched.
    const stored = { id: 3, name: 'Pale malt', type: 'Grain', amount: 4, amount_is_weight: null, pasteurised: null }
    const form = ingredientFormFrom('fermentable', stored, 'ebc')
    const body = ingredientPayload('fermentable', form, 'ebc', stored, { ...form })
    expect(body.amount_is_weight).toBeNull()
    expect(body.pasteurised).toBeNull()
  })
})

describe('the library, for a must', () => {
  const LIBRARY: LibraryEntry[] = [
    { id: 1, name: 'Apple juice (shop-bought, clear)', type: 'Juice', potential: 1.047 },
    { id: 2, name: 'Erythritol', type: 'Sugar' },
    { id: 3, name: 'Honey', type: 'Sugar', yield_percent: 76, potential: 1.035 },
    { id: 4, name: 'Pilsner malt', type: 'Grain', yield_percent: 81 },
    { id: 5, name: 'Dry malt extract, light', type: 'Dry Extract' },
    { id: 6, name: 'Typeless' },
  ]

  it('suggests juice and sugars to a cider, and no juice to a beer', () => {
    expect(suggestedLibraryEntries('cider', 'fermentable', LIBRARY).map((e) => e.name)).toEqual([
      'Apple juice (shop-bought, clear)', 'Erythritol', 'Honey', 'Typeless',
    ])
    expect(suggestedLibraryEntries('beer', 'fermentable', LIBRARY).map((e) => e.name)).toEqual([
      'Erythritol', 'Honey', 'Pilsner malt', 'Dry malt extract, light', 'Typeless',
    ])
    // Hops and yeast have no filter: the whole library, for either.
    expect(suggestedLibraryEntries('cider', 'hop', LIBRARY)).toHaveLength(LIBRARY.length)
    expect(suggestedLibraryEntries(undefined, 'yeast', LIBRARY)).toHaveLength(LIBRARY.length)
  })

  it('suggests the additives a cider uses, and every misc to a beer', () => {
    const miscs = [
      { name: 'Pectic enzyme', type: 'Enzyme' },
      { name: 'Gypsum', type: 'Water Agent' },
      { name: 'Irish moss', type: 'fining' },
    ]
    expect(suggestedLibraryEntries('cider', 'misc', miscs).map((e) => e.name)).toEqual(['Pectic enzyme', 'Irish moss'])
    expect(suggestedLibraryEntries('beer', 'misc', miscs)).toHaveLength(3)
  })

  it('prefills a juice with its gravity, and ticks a sweetener yeast leaves alone', () => {
    const juice = prefillFromLibrary('fermentable', emptyIngredientForm('fermentable', MUST), LIBRARY[0], 'ebc')
    expect(juice).toMatchObject({ type: 'Juice', potential: '1.047', gravityUnit: 'SG', notFermentable: false })

    const sweetener = prefillFromLibrary('fermentable', emptyIngredientForm('fermentable', MUST), LIBRARY[1], 'ebc')
    expect(sweetener).toMatchObject({ type: 'Sugar', notFermentable: true })

    const honey = prefillFromLibrary('fermentable', emptyIngredientForm('fermentable', MUST), LIBRARY[2], 'ebc')
    expect(honey).toMatchObject({ type: 'Sugar', yield: '76', notFermentable: false })
    // The library brings a potential beside the yield; the sugar content wins.
    const body = ingredientPayload('fermentable', { ...honey, name: 'Honey', amount: '1' }, 'ebc')
    expect(body).toMatchObject({ yield_: 76, potential: null })
  })
})
