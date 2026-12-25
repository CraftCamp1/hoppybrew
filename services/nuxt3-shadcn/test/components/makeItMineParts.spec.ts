/** What "Make it mine" put on other pages: the comparison, the way in, and the delivery prices. */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import PlanningFlavourView from '@/components/batch/planning/PlanningFlavourView.vue'
import FlavourComparison from '@/components/flavour/FlavourComparison.vue'
import RecipeDetailActionBar from '@/components/recipe/detail/RecipeDetailActionBar.vue'
import SupplierDeliveryFields from '@/components/suppliers/SupplierDeliveryFields.vue'
import { compareFlavours } from '@/lib/flavours/compare'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' }, BatchFlavourView: { template: '<div data-testid="own-flavours" />' },
  DropdownMenu: slot, DropdownMenuTrigger: slot, DropdownMenuContent: slot, DropdownMenuLabel: slot, DropdownMenuSeparator: true,
  DropdownMenuItem: { template: '<button><slot /></button>' },
}
const held: VueWrapper<any>[] = []
const show = (component: any, props: Record<string, unknown>) => {
  const wrapper = mount(component, { props, global: { stubs } })
  held.push(wrapper)
  return wrapper
}
afterEach(() => {
  held.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.unstubAllGlobals()
})

const flavour = (key: string, strength: 'hint' | 'clear' | 'strong', reason = `${key} reason`) => ({ key, strength, reasons: [reason] }) as any
const RECIPE = (late: string) => ({
  batch_size: 20, og: 1.05, fg: 1.01, ibu: 30,
  fermentables: [{ name: 'Pale Ale Malt', amount: 4.5, color: 3 }],
  hops: [{ name: late, amount: 80, alpha: 12, use: 'Dry Hop', time: 4320 }],
  yeasts: [{ name: 'US-05' }],
})

describe('two beers compared', () => {
  it('says what is gone, weaker, stronger, new and kept, what was lost first', () => {
    const { groups, of, kept } = compareFlavours(
      [flavour('a', 'clear'), flavour('b', 'strong'), flavour('c', 'hint'), flavour('d', 'clear')],
      [flavour('b', 'hint'), flavour('c', 'clear'), flavour('d', 'clear'), flavour('e', 'hint')]
    )
    expect(groups.map(({ change, flavours }) => [change, ...flavours.map(({ key }) => key)])).toEqual([
      ['gone', 'a'], ['weaker', 'b'], ['stronger', 'c'], ['new', 'e'], ['kept', 'd'],
    ])
    expect([of, kept]).toEqual([4, 1])
  })

  it('shows a beer next to itself as the same, and another hop as a change', async () => {
    const same = show(FlavourComparison, { original: RECIPE('Citra'), yours: RECIPE('Citra') })
    expect(same.get('[data-testid="comparison-headline"]').text()).toBe('It should taste like the original.')
    const other = show(FlavourComparison, { original: RECIPE('Citra'), yours: RECIPE('Saaz') })
    expect(other.get('[data-testid="comparison-headline"]').text()).toMatch(/^\d+ of the original's \d+ flavours stay the same\.$/)
    expect(other.get('[data-testid="comparison-gone"]').text()).toContain('In the original:')
  })
})

describe('the flavours of a planned batch', () => {
  const answer = (recipes: Record<string, unknown>) =>
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const found = recipes[url.split('/').pop()!]
      return new Response(JSON.stringify(found ?? { detail: 'Not found' }), { status: found ? 200 : 404, headers: { 'Content-Type': 'application/json' } })
    }))
  const batch = { id: '1', batch_size: 20, recipe: { id: 50, origin_recipe_id: 12 } }

  it('are next to the original for a recipe that was made mine', async () => {
    answer({ 12: { id: 12, made_from: { id: 7, name: 'Example Pale Ale' } }, 7: { id: 7, name: 'Example Pale Ale', ...RECIPE('Citra') } })
    const wrapper = show(PlanningFlavourView, { batch })
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(wrapper.find('[data-testid="flavour-comparison"]').exists()).toBe(true)
    expect(wrapper.get('a').text()).toBe('Example Pale Ale')
    await wrapper.get('[data-testid="planning-flavours-alone"]').trigger('click')
    expect(wrapper.find('[data-testid="own-flavours"]').exists()).toBe(true)
  })

  it.each([
    ['a recipe of its own', { 12: { id: 12, made_from: null } }],
    ['an original that is gone', { 12: { id: 12, made_from: { id: 7 } } }],
  ])('are its own for %s', async (_what, recipes) => {
    answer(recipes)
    const wrapper = show(PlanningFlavourView, { batch })
    await flushPromises()
    expect(wrapper.find('[data-testid="own-flavours"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="planning-flavours-compare"]').exists()).toBe(false)
  })
})

describe('the way in on the recipe page', () => {
  const bar = (props: object) => show(RecipeDetailActionBar, { isEditMode: false, isSnapshot: false, canWrite: true, ...props })

  it('is there for a beer and not for a brewed copy or a cider', async () => {
    const wrapper = bar({ canMakeMine: true })
    await wrapper.get('[data-testid="make-mine-action"]').trigger('click')
    expect(wrapper.emitted('make-mine')).toHaveLength(1)
    expect(bar({ canMakeMine: true, isSnapshot: true }).find('[data-testid="make-mine-action"]').exists()).toBe(false)
    expect(bar({ canMakeMine: false }).find('[data-testid="make-mine-action"]').exists()).toBe(false)
  })
})

describe('the delivery prices of a shop', () => {
  it('go out as they are typed, and hold the save back while they are wrong', async () => {
    const wrapper = show(SupplierDeliveryFields, { modelValue: null, currency: 'EUR' })
    await wrapper.get('[aria-label="Weight 1, in kg"]').setValue('10')
    expect(wrapper.get('[data-testid="supplier-delivery-problem"]').text()).toBe('A weight has no price.')
    expect(wrapper.emitted('update:problem')!.at(-1)).toEqual(['A weight has no price.'])
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()

    await wrapper.get('[aria-label="Price 1, in EUR"]').setValue('5,40')
    await wrapper.get('#delivery-free-from').setValue('100')
    expect(wrapper.emitted('update:problem')!.at(-1)).toEqual([null])
    expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([{ tiers: [{ up_to_kg: 10, price: 5.4 }], free_from: 100, malt_max_kg: null }])

    await wrapper.get('[data-testid="supplier-delivery-add"]').trigger('click')
    expect(wrapper.findAll('[aria-label^="Weight"]')).toHaveLength(2)
    await wrapper.get('#delivery-free-from').setValue('')
    for (const _ of [1, 2]) await wrapper.get('[aria-label="Remove price 1"]').trigger('click')
    expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([null])
  })
})
