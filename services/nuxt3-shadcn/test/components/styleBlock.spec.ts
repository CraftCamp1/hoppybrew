/**
 * The bars of a recipe's Style Targets: what lies outside a bar's usual scale
 * makes the scale longer, and is not drawn at the edge as if it were there.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import StyleBlock from '@/components/recipe/StyleBlock.vue'

/** The range and the marker of the first bar, in percent. */
function bar(props: Record<string, unknown>) {
  const [range, marker] = mount(StyleBlock, { props }).findAll('.relative.h-6 > div')
    .map((div) => (div.element as HTMLElement).style)
  return { left: parseFloat(range.left), width: parseFloat(range.width), marker: parseFloat(marker?.left ?? 'NaN') }
}

describe('Style Targets', () => {
  it('draws a style within the scale where it lies', () => {
    const og = bar({ styleGuideline: { og_min: 1.045, og_max: 1.07 }, recipeOG: 1.095 })
    expect(og.left).toBeCloseTo(25)
    expect(og.width).toBeCloseTo(25)
    expect(og.marker).toBeCloseTo(75)
  })

  it('makes the scale longer for a style that starts below it', () => {
    const og = bar({ styleGuideline: { og_min: 1.01, og_max: 1.07 }, recipeOG: 1.04 })
    // From 1.006 (a little room) to 1.120.
    expect(og.left).toBeCloseTo((0.004 / 0.114) * 100)
    expect(og.width).toBeCloseTo((0.06 / 0.114) * 100)
    expect(og.marker).toBeCloseTo((0.034 / 0.114) * 100)
  })

  it('and for a recipe past its end, which stays on the bar', () => {
    const ibu = bar({ styleGuideline: { ibu_min: 60, ibu_max: 100 }, recipeIBU: 150 })
    expect(ibu.marker).toBeGreaterThan(ibu.left + ibu.width)
    expect(ibu.marker).toBeLessThan(100)
    expect(ibu.width).toBeCloseTo((40 / 154.8) * 100)
  })
})
