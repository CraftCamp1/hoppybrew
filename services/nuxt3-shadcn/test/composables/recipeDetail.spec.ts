/**
 * The recipe page's pure helpers (#66), split out of
 * pages/recipes/[id]/index.vue: the colour swatch, the style name and id, the
 * edit form and its PATCH body, the batch "Start Batch" creates, the snapshot
 * banner's batch label and the stock-link pairs.
 */
import { describe, expect, it } from 'vitest'

import {
  RECIPE_DETAIL_TYPES,
  brewedSnapshotBatchLabel,
  emptyRecipeEditForm,
  formatRecipeGravity,
  RECIPE_NO_COLOUR_HEX,
  recipeDetailSrmColor,
  recipeDetailStyleId,
  recipeDetailStyleName,
  recipeEditFormFrom,
  recipeEditPatch,
  recipeEditStyleId,
  recipeStartBatchBody,
  recipeStartBatchPrefill,
  recipeStockLinkPairs,
} from '@/composables/recipeDetail'
import { getBeerHexFromColor } from '@/lib/beerColor'
import type { BeerStyle } from '@/types/beer-style'
import type { Recipe } from '@/types/recipe'

const RECIPE = {
  id: '42',
  name: 'Citrus IPA',
  type: 'All Grain',
  batch_size: 21.5,
  boil_size: 28,
  boil_time: 60,
  efficiency: 72,
  notes: 'Dry hop on day 5',
  brewer: 'Alice',
} as Recipe

describe('recipeDetailSrmColor', () => {
  it('is a neutral grey when there is no colour', () => {
    expect(recipeDetailSrmColor(null)).toBe(RECIPE_NO_COLOUR_HEX)
    expect(recipeDetailSrmColor(undefined)).toBe(RECIPE_NO_COLOUR_HEX)
    expect(recipeDetailSrmColor(Number.NaN)).toBe(RECIPE_NO_COLOUR_HEX)
  })

  it('is the beer glass colour, so the dot and the glass are one shade', () => {
    for (const srm of [1, 4.4, 9.6, 17, 40]) {
      expect(recipeDetailSrmColor(srm)).toBe(getBeerHexFromColor(srm))
    }
  })

  it('rounds to the nearest step and clamps to 1..40', () => {
    expect(recipeDetailSrmColor(9.6)).toBe(getBeerHexFromColor(10))
    expect(recipeDetailSrmColor(0)).toBe(getBeerHexFromColor(1))
    expect(recipeDetailSrmColor(-3)).toBe(getBeerHexFromColor(1))
    expect(recipeDetailSrmColor(250)).toBe(getBeerHexFromColor(40))
  })
})

describe('the style name and id', () => {
  it('reads the name off an object or takes a string as it is', () => {
    expect(recipeDetailStyleName({ id: 3, name: 'American IPA' })).toBe('American IPA')
    expect(recipeDetailStyleName({ id: 3 } as BeerStyle)).toBe('')
    expect(recipeDetailStyleName('Stout')).toBe('Stout')
    expect(recipeDetailStyleName(null)).toBe('')
    expect(recipeDetailStyleName(undefined)).toBe('')
    expect(recipeDetailStyleName('')).toBe('')
  })

  it('prefers the style_id column, then the nested style, then null', () => {
    expect(recipeDetailStyleId({ style_id: 7, style: { id: 9 } as BeerStyle })).toBe(7)
    expect(recipeDetailStyleId({ style: { id: 9 } as BeerStyle })).toBe(9)
    expect(recipeDetailStyleId({ style: 'Stout' })).toBeNull()
    expect(recipeDetailStyleId({ style: {} as BeerStyle })).toBeNull()
    expect(recipeDetailStyleId({})).toBeNull()
    expect(recipeDetailStyleId(null)).toBeNull()
    expect(recipeDetailStyleId(undefined)).toBeNull()
  })

  it('gives the picker the id as text, and an empty string for no style', () => {
    expect(recipeEditStyleId({ ...RECIPE, style_id: 7 })).toBe('7')
    expect(recipeEditStyleId({ ...RECIPE, style: { id: 9 } as BeerStyle })).toBe('9')
    expect(recipeEditStyleId(RECIPE)).toBe('')
  })
})

describe('formatRecipeGravity', () => {
  it('prints three decimals, or two dashes', () => {
    expect(formatRecipeGravity(1.05)).toBe('1.050')
    expect(formatRecipeGravity(1.0126)).toBe('1.013')
    expect(formatRecipeGravity(0)).toBe('0.000')
    expect(formatRecipeGravity(null)).toBe('--')
    expect(formatRecipeGravity(undefined)).toBe('--')
  })
})

describe('brewedSnapshotBatchLabel', () => {
  it('joins the number and the name, and falls back to the id', () => {
    expect(brewedSnapshotBatchLabel({ id: 31, batch_number: 3, batch_name: ' Citrus IPA - Batch 1 ' }))
      .toBe('#3 Citrus IPA - Batch 1')
    expect(brewedSnapshotBatchLabel({ id: 31, batch_number: 3 })).toBe('#3')
    expect(brewedSnapshotBatchLabel({ id: 31, batch_name: 'Citrus IPA' })).toBe('Citrus IPA')
    expect(brewedSnapshotBatchLabel({ id: 31, batch_number: 0, batch_name: '  ' })).toBe('#31')
    expect(brewedSnapshotBatchLabel({ id: 31 })).toBe('#31')
  })

  it('is null when the recipe carries no batch', () => {
    expect(brewedSnapshotBatchLabel(null)).toBeNull()
    expect(brewedSnapshotBatchLabel(undefined)).toBeNull()
  })
})

describe('the edit form', () => {
  it('offers the four recipe types', () => {
    expect(RECIPE_DETAIL_TYPES).toEqual(['All Grain', 'Partial Mash', 'Extract', 'BIAB'])
  })

  it('starts empty, as an All Grain recipe in litres', () => {
    expect(emptyRecipeEditForm()).toEqual({
      name: '',
      type: 'All Grain',
      batchSize: '',
      batchSizeUnit: 'liters',
      boilTime: '',
      efficiency: '',
      og: '',
      fg: '',
      notes: '',
    })
    expect(emptyRecipeEditForm()).not.toBe(emptyRecipeEditForm())
  })

  it('is filled from the recipe, numbers as text', () => {
    expect(recipeEditFormFrom(RECIPE)).toEqual({
      name: 'Citrus IPA',
      type: 'All Grain',
      batchSize: '21.5',
      batchSizeUnit: 'liters',
      boilTime: '60',
      efficiency: '72',
      og: '',
      fg: '',
      notes: 'Dry hop on day 5',
    })
  })

  it('leaves a missing or zero number empty and defaults the type', () => {
    const bare = { id: '1', name: '', type: '', batch_size: 0, boil_size: 0, boil_time: 0, efficiency: 0 } as Recipe
    expect(recipeEditFormFrom(bare)).toEqual({
      name: '',
      type: 'All Grain',
      batchSize: '',
      batchSizeUnit: 'liters',
      boilTime: '',
      efficiency: '',
      og: '',
      fg: '',
      notes: '',
    })
  })
})

describe('recipeEditPatch', () => {
  it('sends the declared keys, numbers as numbers and the style as style_id', () => {
    const body = recipeEditPatch(recipeEditFormFrom(RECIPE), '7')
    expect(body).toEqual({
      name: 'Citrus IPA',
      type: 'All Grain',
      style_id: 7,
      batch_size: 21.5,
      boil_time: 60,
      efficiency: 72,
      og: null,
      fg: null,
      notes: 'Dry hop on day 5',
    })
    // The order is the order the request has always been sent in, with the
    // OG and FG boxes (2.1.0) before the notes.
    expect(Object.keys(body)).toEqual([
      'name', 'type', 'style_id', 'batch_size', 'boil_time', 'efficiency', 'og', 'fg', 'notes',
    ])
  })

  it('sends the OG and FG as numbers, and an empty box as null, which unsets it', () => {
    const typed = recipeEditFormFrom({ ...RECIPE, og: 1.052, fg: 1.011 } as Recipe)
    expect([typed.og, typed.fg]).toEqual(['1.052', '1.011'])
    const body = recipeEditPatch(typed, '')
    expect([body.og, body.fg]).toEqual([1.052, 1.011])
    // A decimal comma is read; never 0 for empty (Gravity refuses 0 with a 422).
    expect(recipeEditPatch({ ...typed, og: ' 1,048 ', fg: '' }, '')).toMatchObject({ og: 1.048, fg: null })
    // Text that is not a number goes as typed, so the 422 names the box
    // instead of a NaN becoming null and silently unsetting the OG.
    expect(recipeEditPatch({ ...typed, og: 'high' }, '').og).toBe('high')
  })

  it('clears the style with null and leaves an empty number out of the JSON, the gravities null', () => {
    const body = recipeEditPatch({ ...emptyRecipeEditForm(), name: 'X' }, '')
    expect(body.style_id).toBeNull()
    expect(JSON.parse(JSON.stringify(body))).toEqual({
      name: 'X',
      type: 'All Grain',
      style_id: null,
      og: null,
      fg: null,
      notes: '',
    })
  })
})

describe('Start Batch', () => {
  it('creates batch 1 of the recipe, brewed today', () => {
    const body = recipeStartBatchBody(RECIPE, '42', '2026-12-12')
    expect(body).toEqual({
      recipe_id: 42,
      batch_name: 'Citrus IPA - Batch 1',
      batch_number: 1,
      batch_size: 21.5,
      brewer: 'Alice',
      brew_date: '2026-12-12',
    })
    expect(Object.keys(body)).toEqual([
      'recipe_id', 'batch_name', 'batch_number', 'batch_size', 'brewer', 'brew_date',
    ])
  })

  it('defaults the size to 20 and the brewer to an empty string', () => {
    const bare = { name: 'Bare', batch_size: 0 } as Recipe
    expect(recipeStartBatchBody(bare, '5', '2026-12-12')).toMatchObject({ batch_size: 20, brewer: '' })
    expect(recipeStartBatchPrefill(bare, '5')).toEqual({
      recipe_id: '5',
      recipe_name: 'Bare',
      batch_size: 20,
      brewer: '',
    })
  })

  it('pre-fills the new-batch form with the recipe id as it is in the URL', () => {
    expect(recipeStartBatchPrefill(RECIPE, '42')).toEqual({
      recipe_id: '42',
      recipe_name: 'Citrus IPA',
      batch_size: 21.5,
      brewer: 'Alice',
    })
  })
})

describe('recipeStockLinkPairs', () => {
  it('pairs each linked line with its stock item, in the lines\' order', () => {
    expect(
      recipeStockLinkPairs([
        { id: 5, stock_item_id: 11 },
        { id: 6 },
        { id: 7, stock_item_id: null },
        { stock_item_id: 12 },
        { id: '8', stock_item_id: '13' },
        { id: 0, stock_item_id: 14 },
      ])
    ).toEqual([
      [5, 11],
      [8, 13],
    ])
  })

  it('is empty for no lines', () => {
    expect(recipeStockLinkPairs([])).toEqual([])
    expect(recipeStockLinkPairs(null)).toEqual([])
    expect(recipeStockLinkPairs(undefined)).toEqual([])
  })
})
