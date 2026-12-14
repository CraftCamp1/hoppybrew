import { describe, it, expect } from 'vitest'
import { detectRecipeCharacter } from '@/composables/useRecipeCharacter'

describe('detectRecipeCharacter', () => {
  it('detects sour from a mixed-fermentation culture', () => {
    const recipe = {
      yeasts: [{ name: 'Roeselare Ale Blend', laboratory: 'Wyeast', product_id: '3763' }],
      fermentables: [{ name: 'Vienna Malt' }],
    }
    expect(detectRecipeCharacter(recipe)).toContain('sour')
  })

  it('detects sour from a Lactobacillus/Brett culture in misc', () => {
    const recipe = { miscs: [{ name: 'Lactobacillus blend', use_for: 'Souring' }] }
    expect(detectRecipeCharacter(recipe)).toContain('sour')
  })

  it('does NOT read lactose (milk stout) as sour', () => {
    const recipe = {
      fermentables: [{ name: 'Lactose' }, { name: 'Pale Malt' }],
      miscs: [{ name: 'Lactose', use_for: 'Sweetness' }],
    }
    expect(detectRecipeCharacter(recipe)).not.toContain('sour')
  })

  it('detects roast from roasted grains but not from crystal/caramel', () => {
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Roasted Barley' }] })).toContain('roast')
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Chocolate Malt' }] })).toContain('roast')
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Caramel/Crystal Malt - 60L' }] })).not.toContain('roast')
  })

  it('detects smoke from smoked malt', () => {
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Weyermann Rauchmalz' }] })).toContain('smoke')
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Smoked Malt' }] })).toContain('smoke')
  })

  it('returns an empty array for a clean recipe or missing input', () => {
    expect(detectRecipeCharacter({ fermentables: [{ name: 'Pale Malt' }], yeasts: [{ name: 'US-05' }] })).toEqual([])
    expect(detectRecipeCharacter(null)).toEqual([])
    expect(detectRecipeCharacter(undefined)).toEqual([])
    expect(detectRecipeCharacter({})).toEqual([])
  })

  it('returns signals sorted and deduplicated', () => {
    const recipe = {
      yeasts: [{ name: 'Brett Brux' }],
      fermentables: [{ name: 'Roasted Barley' }, { name: 'Smoked Malt' }],
    }
    expect(detectRecipeCharacter(recipe)).toEqual(['roast', 'smoke', 'sour'])
  })
})
