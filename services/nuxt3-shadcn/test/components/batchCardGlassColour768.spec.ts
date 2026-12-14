import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BatchCard from '@/components/BatchCard.vue'
import BeerGlass from '@/components/BeerGlass.vue'
import type { Batch } from '@/composables/useBatches'
import { getBeerHexFromColor } from '@/lib/beerColor'

/**
 * #768: every glass on the Batches cards was pale, a stout's too. The card
 * read `batch.srm_color`, which the API never sends; the colour comes with the
 * batch's recipe copy as `recipe.est_color` (SRM, as on the recipe pages).
 */
const batch = (est_color: number | null): Batch => ({
  id: '1',
  recipe_id: '10',
  batch_name: 'Test Stout',
  batch_size: 20,
  status: 'fermenting',
  brew_date: '2024-11-01',
  created_at: '2024-11-01',
  updated_at: '2024-11-01',
  recipe: { id: 10, name: 'Test Stout', est_color },
})

const fill = (est_color: number | null): string => {
  const wrapper = mount(BatchCard, {
    props: { batch: batch(est_color) },
    global: { components: { BeerGlass }, stubs: { OwnerBadge: true, Icon: true } },
  })
  // The beer gradient comes first; its middle stop is the colour itself.
  const stops = wrapper.findAll('stop')
  return (stops[1].attributes('style') || '').toLowerCase()
}

const hexToRgb = (hex: string): string => {
  const n = parseInt(hex.slice(1), 16)
  return `rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`
}

const shows = (style: string, hex: string) =>
  style.includes(hex.toLowerCase()) || style.includes(hexToRgb(hex))

describe('BatchCard glass colour (#768)', () => {
  it('draws a stout dark, from its recipe colour', () => {
    const style = fill(40)
    expect(shows(style, getBeerHexFromColor(40))).toBe(true)
    expect(shows(style, getBeerHexFromColor(null))).toBe(false)
  })

  it('draws a pale beer pale and an amber one amber', () => {
    expect(shows(fill(3), getBeerHexFromColor(3))).toBe(true)
    expect(shows(fill(15), getBeerHexFromColor(15))).toBe(true)
  })

  it('falls back to the neutral glass when the recipe has no colour', () => {
    expect(shows(fill(null), getBeerHexFromColor(null))).toBe(true)
  })
})
