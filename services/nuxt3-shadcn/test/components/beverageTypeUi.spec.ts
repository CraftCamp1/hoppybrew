/**
 * What a beverage type changes on screen in this release
 * (docs/beverage-types.md): the badge, and the name of a batch's second phase.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BatchCard from '@/components/BatchCard.vue'
import BeverageTypeBadge from '@/components/BeverageTypeBadge.vue'
import BatchPhaseNavigation from '@/components/batch/BatchPhaseNavigation.vue'
import type { Batch } from '@/composables/useBatches'

const batch = (over: Partial<Batch> = {}): Batch =>
  ({
    id: '1',
    recipe_id: '1',
    batch_name: 'Batch',
    batch_size: 20,
    status: 'brewing',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...over,
  }) as Batch

describe('BeverageTypeBadge', () => {
  it('names a cider, with the cider icon', () => {
    const badge = mount(BeverageTypeBadge, { props: { type: 'cider' } })

    expect(badge.text()).toBe('Cider')
    expect(badge.attributes('data-testid')).toBe('beverage-type-badge-cider')
    expect(badge.html()).toContain('mdi:food-apple')
  })

  it('names a beer', () => {
    const badge = mount(BeverageTypeBadge, { props: { type: 'beer' } })

    expect(badge.text()).toBe('Beer')
    expect(badge.html()).toContain('mdi:beer')
  })

  it.each([undefined, null, 'sake'])('reads %s as a beer', (type) => {
    const badge = mount(BeverageTypeBadge, { props: { type } })

    expect(badge.text()).toBe('Beer')
    expect(badge.attributes('data-testid')).toBe('beverage-type-badge-beer')
  })
})

describe('the phase navigation', () => {
  const labels = (batchData?: Batch) => {
    const nav = mount(BatchPhaseNavigation, {
      props: { currentPhase: 'brewing', viewingPhase: null, batchData },
    })
    return {
      nav,
      names: ['planning', 'brewing', 'fermenting', 'conditioning', 'complete'].map((key) =>
        nav.get(`[data-testid="phase-nav-${key}"] p`).text()
      ),
    }
  }
  const BEER = ['Planning', 'Brewing', 'Fermentation', 'Conditioning', 'Complete']

  it('is unchanged for a beer', () => {
    expect(labels(batch({ beverage_type: 'beer' })).names).toEqual(BEER)
  })

  it('is unchanged for a batch with no type, and with no batch at all', () => {
    expect(labels(batch()).names).toEqual(BEER)
    expect(labels().names).toEqual(BEER)
  })

  it('calls a cider\'s second phase Must', () => {
    const { nav, names } = labels(batch({ beverage_type: 'cider' }))

    expect(names).toEqual(['Planning', 'Must', 'Fermentation', 'Conditioning', 'Complete'])
    expect(nav.text()).toContain('Current: Must')
    expect(nav.get('[data-testid="phase-nav-brewing"] [title]').attributes('title')).toBe(
      'Must - Current Phase'
    )
    expect(nav.text()).not.toContain('Brewing')
  })
})

describe('BatchCard', () => {
  const stubs = { BeerGlass: true, OwnerBadge: true, Icon: true }

  it('shows no type unless the list asks for it', () => {
    const card = mount(BatchCard, {
      props: { batch: batch({ beverage_type: 'cider' }) },
      global: { stubs },
    })

    expect(card.find('[data-testid^="beverage-type-badge"]').exists()).toBe(false)
  })

  it('shows the type when the list holds more than one', () => {
    const card = mount(BatchCard, {
      props: { batch: batch({ beverage_type: 'cider' }), showBeverageType: true },
      global: { stubs },
    })

    expect(card.get('[data-testid="beverage-type-badge-cider"]').text()).toBe('Cider')
  })
})
