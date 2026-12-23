/**
 * The expected flavours of a beer on screen: lit on the wheel, listed with
 * their reasons, and held next to what was tasted.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import BatchFlavourView from '@/components/batch/BatchFlavourView.vue'
import BatchTasteSheet from '@/components/batch/BatchTasteSheet.vue'
import FermentationTracker from '@/components/batch/FermentationTracker.vue'
import ExpectedFlavours from '@/components/flavour/ExpectedFlavours.vue'
import ExpectedFlavoursFold from '@/components/flavour/ExpectedFlavoursFold.vue'
import FlavourWheel from '@/components/flavour/FlavourWheel.vue'
import { DRY_CIDER, PALE_ALE } from '../fixtures/expectedFlavourBeers'
import { specGlobals } from '../utils/specGlobals'

vi.mock('@/lib/echarts', () => ({ drawChart: () => ({ destroy: () => {}, setOption: () => {} }) }))

const held: VueWrapper<any>[] = []
const show = (component: any, props: Record<string, unknown> = {}, slots = {}) => {
  const wrapper = mount(component, { props, slots, global: { stubs: { Icon: true } }, attachTo: document.body })
  held.push(wrapper)
  return wrapper
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('reduce'),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
  }))
})
afterEach(() => {
  held.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.unstubAllGlobals()
})

describe('the wheel of one beer', () => {
  it('lights the expected flavours, further out the stronger, and says it in words', () => {
    const wrapper = show(FlavourWheel, { expected: { pine: 'strong', caramel: 'hint' }, tasted: ['pine', 'butter'] })
    expect(wrapper.findAll('[data-testid="flavour-lit"]')).toHaveLength(2)
    expect(wrapper.findAll('[data-testid="flavour-tasted"]')).toHaveLength(2)
    const label = (key: string) => wrapper.get(`[data-segment="flavour:${key}"]`).attributes('aria-label')
    expect(label('pine')).toBe('Pine. Expected: strong. You tasted it')
    expect(label('caramel')).toBe('Caramel. Expected: a hint')
    expect(label('butter')).toContain('Not expected. You tasted it')
    expect(wrapper.get('[data-testid="flavour-wheel-strengths"]').text()).toMatch(/a hint.*clear.*strong/s)
    expect(wrapper.find('[data-testid="flavour-wheel-sources"]').exists()).toBe(false)
  })

  it('is the plain wheel without them', () => {
    const wrapper = show(FlavourWheel, { tasted: ['pine'] })
    for (const id of ['flavour-lit', 'flavour-tasted', 'flavour-wheel-strengths']) expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false)
  })
})

describe('the expected flavours', () => {
  it('are listed with strength and reason, and open the card with why', async () => {
    const wrapper = show(ExpectedFlavours, { input: PALE_ALE })
    expect(wrapper.get('[data-testid="expected-note"]').text()).toBe('An estimate from the recipe. Your beer can taste different.')
    const row = wrapper.get('[data-testid="expected-pine"]')
    expect(row.text()).toMatch(/Pine\s*Clear/)
    expect(row.text()).toContain('added in the last minutes of the boil')
    expect(wrapper.get('[data-testid="not-expected"]').text()).toContain('Not expected: banana and clove.')
    expect(wrapper.find('[data-testid="expected-unknown"]').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/\d %|\d\/\d/)

    await row.trigger('click')
    await flushPromises()
    const why = document.body.querySelector('[data-testid="why-expected"]')!
    expect(why.textContent).toContain('Why expected here')
    expect(why.textContent).toContain('added in the last minutes of the boil')
  })

  it('are in three groups once something was tasted', () => {
    const wrapper = show(ExpectedFlavours, { input: PALE_ALE, tasted: [{ key: 'pine' }, { key: 'butter' }, { key: 'from-the-future' }] })
    const group = (key: string) => wrapper.get(`[data-testid="expected-group-${key}"]`)
    expect(group('found').text()).toContain('Expected and found')
    expect(group('found').find('[data-testid="expected-pine"]').exists()).toBe(true)
    expect(group('missed').find('[data-testid="expected-caramel"]').exists()).toBe(true)
    expect(group('surprises').find('[data-testid="expected-butter"]').exists()).toBe(true)
    // A flavour of a newer version has a name and no card.
    expect(group('surprises').get('[data-testid="expected-from-the-future"]').element.tagName).toBe('DIV')
  })

  it('name what is not known, and say so when there is nothing', () => {
    const none = { ...PALE_ALE, fermentables: [], hops: [], yeasts: [], additions: [{ name: 'Dragon scales', grams: 5 }], ibu: null, og: null, fg: null, abv: null }
    const wrapper = show(ExpectedFlavours, { input: none })
    expect(wrapper.find('[data-testid="expected-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="flavour-wheel"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="expected-empty"]').text()).toContain('Not known to HoppyBrew, so not counted: Dragon scales.')
  })

  it('call a cider a cider', () => {
    expect(show(ExpectedFlavours, { input: DRY_CIDER }).get('[data-testid="expected-note"]').text()).toContain('Your cider can')
  })
})

describe('folded', () => {
  it('makes nothing until it is opened', async () => {
    const wrapper = show(ExpectedFlavoursFold, { hint: 'What it should taste of.' }, { default: '<p data-testid="inside">wheel</p>' })
    const button = wrapper.get('button')
    expect(button.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[data-testid="inside"]').exists()).toBe(false)
    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('[data-testid="inside"]').exists()).toBe(true)
  })
})

const WHEAT_BEER = {
  id: 41,
  status: 'conditioning',
  beverage_type: 'beer',
  batch_size: 20,
  conditioning_start_date: '2026-12-14',
  conditioning_temp_c: 3,
  measured_og: 1.05,
  taste_flavours: null as string[] | null,
  fermentation_profile_id: 7 as number | null,
  inventory_fermentables: [{ name: 'Wheat malt', type: 'Grain', amount: 2.5 }, { name: 'Pilsner malt', type: 'Grain', amount: 2.5 }],
  inventory_hops: [],
  inventory_yeasts: [{ name: 'Hefeweizen' }],
  inventory_miscs: [],
}
const answer = (plan: () => unknown, tastings: () => unknown = () => []) => {
  const fetchMock = vi.fn((url: string) => {
    const body = url.includes('/fermentation/plan') ? plan() : url.includes('/tastings') ? tastings() : []
    return Promise.resolve({ ok: true, status: 200, statusText: 'OK', json: () => Promise.resolve(body) })
  })
  specGlobals.fetch = fetchMock
  return fetchMock
}
const plansAsked = (fetchMock: ReturnType<typeof answer>) => fetchMock.mock.calls.filter(([url]) => url.includes('/fermentation/plan')).length
const TASTINGS = [
  { id: 8, tasted_at: '2026-12-16T00:00:00Z', rating: 80, notes: null, flavours: [{ key: 'clove', strength: 1 }, { key: 'butter', strength: 3 }] },
  { id: 7, tasted_at: '2026-12-02T00:00:00Z', rating: 60, notes: 'Young.', flavours: [{ key: 'green-apple', strength: 2 }] },
]
const strength = (wrapper: VueWrapper<any>, key: string) => wrapper.get(`[data-testid="expected-${key}"] [data-testid="flavour-strength"]`).text()

describe('of a batch', () => {
  it('take the temperature the batch was fermented at', async () => {
    const fetchMock = answer(() => ({ steps: [{ temperature_c: 23 }] }))
    const wrapper = show(BatchFlavourView, { batch: WHEAT_BEER })
    expect(strength(wrapper, 'banana')).toBe('Clear')
    await flushPromises()
    expect(strength(wrapper, 'banana')).toBe('Strong')
    expect(strength(wrapper, 'clove')).toBe('A hint')
    expect(plansAsked(fetchMock)).toBe(1)
  })

  it('do without it when there is no plan, or no connection', async () => {
    const offline = answer(() => { throw new Error('offline') })
    const wrapper = show(BatchFlavourView, { batch: WHEAT_BEER })
    await flushPromises()
    expect(strength(wrapper, 'banana')).toBe('Clear')
    offline.mockClear()
    show(BatchFlavourView, { batch: { ...WHEAT_BEER, fermentation_profile_id: null } })
    await flushPromises()
    expect(plansAsked(offline)).toBe(0)
  })

  it('stand next to the latest tasting, with how strong each flavour was', async () => {
    answer(() => null, () => TASTINGS)
    const wrapper = show(BatchFlavourView, { batch: { ...WHEAT_BEER, id: 51, taste_flavours: ['clove', 'butter'] } })
    // Before the tastings are read: the batch's own copy, which has no strengths.
    const surprises = () => wrapper.get('[data-testid="expected-group-surprises"]')
    expect(surprises().text()).toContain('Butter')
    expect(surprises().find('[data-testid="flavour-strength"]').exists()).toBe(false)
    await flushPromises()
    expect(strength(wrapper, 'butter')).toBe('Strong')
    expect(wrapper.get('[data-testid="expected-group-found"]').find('[data-testid="expected-clove"]').exists()).toBe(true)
    // The older one does not count.
    expect(wrapper.find('[data-testid="expected-green-apple"]').exists()).toBe(false)
  })

  it('open the sheet on a new tasting, or on the latest one', async () => {
    answer(() => null, () => TASTINGS)
    expect(show(BatchFlavourView, { batch: { ...WHEAT_BEER, id: 52 } }).find('[data-testid="flavour-taste"]').exists()).toBe(false)
    const wrapper = show(BatchFlavourView, { batch: { ...WHEAT_BEER, id: 52 }, canTaste: true })
    await flushPromises()
    const sheet = () => wrapper.getComponent(BatchTasteSheet)
    await wrapper.get('[data-testid="flavour-taste"]').trigger('click')
    expect(sheet().props()).toMatchObject({ open: true, batchId: 52, tasting: null })
    sheet().vm.$emit('update:open', false)
    const edit = wrapper.get('[data-testid="flavour-taste-edit"]')
    expect(edit.text()).toBe('Edit the latest (16 Dec 2026)')
    await edit.trigger('click')
    expect(sheet().props()).toMatchObject({ open: true, tasting: { id: 8 } })
    sheet().vm.$emit('saved')
    expect(wrapper.emitted('taste-saved')).toHaveLength(1)
  })

  it('have nothing to edit before the first tasting', async () => {
    answer(() => null)
    const wrapper = show(BatchFlavourView, { batch: { ...WHEAT_BEER, id: 53 }, canTaste: true })
    await flushPromises()
    expect(wrapper.get('[data-testid="flavour-taste"]').text()).toBe('Add a tasting')
    expect(wrapper.find('[data-testid="flavour-taste-edit"]').exists()).toBe(false)
  })
})

describe('the Flavour view of the conditioning page', () => {
  it('is a tab, remembered, and passes on that a tasting was saved', async () => {
    specGlobals.useState('current-user', () => null).value = { id: 1, role: 'brewer', username: 'brewer' }
    specGlobals.useState('current-user-loaded', () => false).value = true
    answer(() => null)
    const wrapper = show(FermentationTracker, { batchId: 41, phase: 'conditioning', batch: WHEAT_BEER })
    await flushPromises()
    expect(wrapper.find('[data-testid="flavour-view"]').exists()).toBe(false)
    await wrapper.get('[data-testid="view-flavour"]').trigger('click')
    await vi.waitFor(() => expect(wrapper.find('[data-testid="flavour-view"] [data-testid="flavour-taste"]').exists()).toBe(true))
    wrapper.getComponent(BatchTasteSheet).vm.$emit('saved')
    expect(wrapper.emitted('taste-saved')).toHaveLength(1)
    expect(JSON.stringify(localStorage)).toContain('flavour')
  })
})
