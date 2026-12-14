import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import StyleComparisonCard from '@/components/batch/StyleComparisonCard.vue'

const styleGuide = {
  abv: { min: 5.5, max: 7.5 },
  ibu: { min: 40, max: 70 },
  og: { min: 1.056, max: 1.07 },
  fg: { min: 1.008, max: 1.014 },
  color: { min: 6, max: 14 },
}

const recipeStats = { abv: 6.2, ibu: 55, og: 1.064, fg: 1.012, color: 12 }

describe('BatchStyleComparisonCard (StyleComparisonCard.vue)', () => {
  const factory = () =>
    mount(StyleComparisonCard, {
      props: { recipeStats, styleGuide, styleName: 'American IPA' },
    })

  it('renders the style name and recipe vitals', () => {
    const text = factory().text()
    expect(text).toContain('American IPA')
    expect(text).toContain('6.2%') // ABV value
    expect(text).toContain('55') // IBU value
    expect(text).toContain('1.064') // OG value
  })

  it('renders the style range min/max labels', () => {
    const text = factory().text()
    expect(text).toContain('5.5%') // abv min
    expect(text).toContain('7.5%') // abv max
    expect(text).toContain('40') // ibu min
    expect(text).toContain('70') // ibu max
  })

  it('emits openSelector when the style chip is clicked', async () => {
    const wrapper = factory()
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('openSelector')).toBeTruthy()
  })
})
