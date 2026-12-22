/**
 * The batch pages' shared components, on a cider batch (docs/beverage-types.md):
 * the header's type badge, the Must phase in place of the brew day, the juice
 * and sugars card and the style card without the figures a cider has none of.
 * Each is also held to what it shows a beer.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BatchBrewingPhase from '@/components/batch/BatchBrewingPhase.vue'
import BatchHeader from '@/components/batch/BatchHeader.vue'
import StyleComparisonCard from '@/components/batch/StyleComparisonCard.vue'
import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import { asBatch } from '../utils/batchFixture'
import { specGlobals } from '../utils/specGlobals'

const passThrough = { template: '<div><slot /></div>' }

describe('the batch header', () => {
  const mountHeader = async (beverageType: string | undefined) => {
    useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
    useState<boolean>('current-user-loaded', () => false).value = true
    const wrapper = mount(BatchHeader, {
      props: {
        batch: asBatch({
          id: 7, batch_name: 'Dry House Cider #1', batch_number: 3, batch_size: 20, status: 'planning',
          owner_id: 1, owner: null, ...(beverageType ? { beverage_type: beverageType } : {}),
        }),
        currentPhase: 'planning',
      },
      global: {
        stubs: {
          DropdownMenu: passThrough, DropdownMenuTrigger: passThrough, DropdownMenuContent: passThrough,
          DropdownMenuLabel: passThrough, DropdownMenuSeparator: { template: '<hr />' },
          DropdownMenuItem: passThrough, OwnerBadge: true, OwnerReassign: true,
        },
      },
    })
    await flushPromises()
    return wrapper
  }

  beforeEach(() => {
    specGlobals.clearNuxtState?.()
    vi.stubGlobal('fetch', vi.fn())
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('says a cider batch is a cider', async () => {
    const wrapper = await mountHeader('cider')
    expect(wrapper.get('[data-testid="beverage-type-badge-cider"]').text()).toContain('Cider')
  })

  it('has no type badge on a beer batch, as before', async () => {
    for (const type of ['beer', undefined]) {
      const wrapper = await mountHeader(type)
      expect(wrapper.find('[data-testid^="beverage-type-badge-"]').exists()).toBe(false)
      wrapper.unmount()
    }
  })
})

describe('the brewing phase', () => {
  const respond = (body: unknown) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })
  let fetchMock: ReturnType<typeof vi.fn>
  beforeEach(() => {
    fetchMock = vi.fn(() => respond([]))
    specGlobals.fetch = fetchMock
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  const workflow = (name: string) => ({
    name,
    emits: ['refetch', 'steps-changed'],
    template: `<div data-testid="${name}"><button class="changed" @click="$emit('steps-changed')" /><button class="refetch" @click="$emit('refetch')" /></div>`,
  })
  const mountPhase = (batch: Record<string, unknown>) =>
    mount(BatchBrewingPhase, {
      props: { batch: { id: 12, batch_name: 'Batch 12', status: 'brewing', brew_date: '2026-12-22', ...batch } },
      global: { stubs: { BatchBrewDayWorkflow: workflow('brew-day'), MustWorkflow: workflow('must'), Icon: true } },
    })

  it('is the brew day for a beer, worded as before', async () => {
    const wrapper = mountPhase({ beverage_type: 'beer' })
    await flushPromises()

    expect(wrapper.find('[data-testid="brew-day"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="must"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="brew-day-title"]').text()).toMatch(/^Brew Day - /)
    expect(wrapper.text()).toContain('Active brewing session for')
    expect(wrapper.get('textarea').attributes('placeholder')).toBe('Add brew day notes...')
  })

  it('is the must day for a cider', async () => {
    const wrapper = mountPhase({ beverage_type: 'cider' })
    await flushPromises()

    expect(wrapper.find('[data-testid="must"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="brew-day"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="brew-day-title"]').text()).toMatch(/^Must day - /)
    expect(wrapper.text()).toContain('Preparing the must for')
    expect(wrapper.get('textarea').attributes('placeholder')).toBe('Add must day notes...')
  })

  it('reads the Brew Log again when a step is recorded, and passes both events up', async () => {
    const wrapper = mountPhase({ beverage_type: 'cider' })
    await flushPromises()
    const notesAsked = () => fetchMock.mock.calls.filter(([url]) => /\/batches\/12\/annotations$/.test(String(url))).length
    const before = notesAsked()

    await wrapper.get('[data-testid="must"] .changed').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="must"] .refetch').trigger('click')

    expect(notesAsked()).toBe(before + 1)
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(wrapper.emitted('refetch')).toHaveLength(1)
  })
})

describe('the juice and sugars card', () => {
  const row = (over: Partial<FermentablePlanningRow>): FermentablePlanningRow => ({
    batch_item_id: 31, name: 'Apple juice, fresh-pressed', amount: 17, originalAmount: 17, savedAmount: 17,
    percentage: 0, stockAmount: 0, stockUnit: 'kg', onOrder: false, orderAmount: 0, ...over,
  })
  const ROWS = [
    row({}),
    row({ batch_item_id: 32, name: 'Supermarket apple juice', amount: 3 }),
    row({ batch_item_id: 33, name: 'Table sugar', amount: 0.5 }),
    row({ batch_item_id: 34, name: 'Erythritol', amount: 0.2, stockAmount: 1 }),
  ]
  const SOURCES = [
    { id: 31, name: 'Apple juice, fresh-pressed', amount: 17, amount_is_weight: false, potential: 1.05 },
    { id: 32, name: 'Supermarket apple juice', amount: 3, amount_is_weight: false, potential: 1.046, pasteurised: true, has_preservatives: true },
    { id: 33, name: 'Table sugar', amount: 0.5, amount_is_weight: true, yield_: 100 },
    { id: 34, name: 'Erythritol', amount: 0.2, amount_is_weight: true, yield_: 100, not_fermentable: true },
  ]
  const mountCard = (props: Record<string, unknown> = {}) =>
    mount(FermentablesCard, {
      props: {
        rows: structuredClone(ROWS), weight: '20.7', needShoppingCount: 1, onOrderCount: 0,
        must: true, title: 'Juice and sugars', sources: SOURCES, ...props,
      },
      global: { stubs: { Icon: true, NuxtLink: true } },
    })

  it('totals litres and kilograms apart, under its own title', () => {
    const wrapper = mountCard()

    expect(wrapper.text()).toContain('Juice and sugars')
    expect(wrapper.get('[data-testid="must-total"]').text()).toBe('Total: 20 L + 0.7 kg')
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toContain('Strength')
    expect(headers).not.toContain('%')
    expect(headers).not.toContain('Color')
  })

  it('shows each row in its own unit with its strength and what its label says', () => {
    const wrapper = mountCard()
    const rows = wrapper.findAll('tbody tr')

    expect(rows.map((tr) => tr.get('[data-testid="must-row-strength"]').text())).toEqual([
      'SG 1.050', 'SG 1.046', '100% sugar', '100% sugar',
    ])
    expect(rows.map((tr) => tr.get('[data-testid="fermentable-amount"]').attributes('aria-label'))).toEqual([
      'Apple juice, fresh-pressed amount in L',
      'Supermarket apple juice amount in L',
      'Table sugar amount in kg',
      'Erythritol amount in kg',
    ])
    expect(rows[0].text()).not.toContain('pasteurised')
    expect(rows[1].text()).toContain('pasteurised')
    expect(rows[1].find('[data-testid="must-row-preservatives"]').exists()).toBe(true)
    expect(rows[3].text()).toContain('not fermented')
  })

  it('tracks no stock for juice: no shortage tint, no shopping button', () => {
    const wrapper = mountCard()
    const [juice, , sugar] = wrapper.findAll('tbody tr')

    expect(juice.get('[data-testid="must-row-untracked"]').text()).toBe('not tracked in stock')
    expect(juice.classes().join(' ')).not.toMatch(/bg-red|bg-amber|bg-orange/)
    expect(juice.findAll('button').filter((b) => /shopping list/.test(b.attributes('title') ?? ''))).toHaveLength(0)
    // The sugar is weighed and kept in stock, like a malt.
    expect(sugar.find('[data-testid="must-row-untracked"]').exists()).toBe(false)
    expect(sugar.classes().join(' ')).toMatch(/bg-red/)
  })

  it('is the malt card it always was without the must props', () => {
    const wrapper = mount(FermentablesCard, {
      props: { rows: [row({ name: 'Pale Ale Malt', amount: 4.5, percentage: 100, color: 3 })], weight: '4.5', needShoppingCount: 1, onOrderCount: 0 },
      global: { stubs: { Icon: true, NuxtLink: true } },
    })

    expect(wrapper.text()).toContain('Fermentables')
    expect(wrapper.text()).toContain('Total: 4.5kg')
    expect(wrapper.find('[data-testid="must-total"]').exists()).toBe(false)
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toEqual(['Ingredient', 'Required', '%', 'Color', 'On Hand', 'Status', 'Action'])
    expect(wrapper.find('[data-testid="must-row-strength"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="must-row-untracked"]').exists()).toBe(false)
  })
})

describe('the style card', () => {
  const range = { min: 1, max: 2 }
  const props = {
    recipeStats: { abv: 7.6, ibu: 0, og: 1.062, fg: 1.004, color: 0 },
    styleGuide: { abv: { min: 5, max: 8 }, ibu: range, og: { min: 1.045, max: 1.065 }, ebc: range },
    styleName: 'New World Cider',
  }
  const labels = (wrapper: ReturnType<typeof mount>) =>
    wrapper.findAll('span.w-10').map((span) => span.text())

  it('draws all four bars for a beer, as before', () => {
    const wrapper = mount(StyleComparisonCard, { props: props as never, global: { stubs: { Icon: true } } })
    expect(labels(wrapper)).toEqual(['ABV', 'IBU', 'OG', 'EBC'])
  })

  it('draws only strength and gravity for a cider', () => {
    const wrapper = mount(StyleComparisonCard, {
      props: { ...props, figures: ['abv', 'og'], icon: 'mdi:food-apple' } as never,
      global: { stubs: { Icon: true } },
    })
    expect(labels(wrapper)).toEqual(['ABV', 'OG'])
    expect(wrapper.text()).not.toContain('IBU')
    expect(wrapper.text()).not.toContain('EBC')
  })
})
