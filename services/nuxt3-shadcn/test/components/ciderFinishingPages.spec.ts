/**
 * Where a cider's stabilising and back-sweetening show outside their own
 * card (docs/beverage-types.md), and that a beer sees none of it:
 *
 *  - the Fermentation page has the After fermentation card above "Keg or
 *    bottle it", the Conditioning page has it in its Setup view;
 *  - the warning about a fermentable sweetener in a cider that was not
 *    stabilised is under the Conditioning header and in the packaging sheet,
 *    which also says which ABV the save will store;
 *  - the results name the fermented and the final ABV and whether the cider
 *    was stabilised;
 *  - the dashboard's key figures are split by type once there are two;
 *  - the planning page's yeast card and its banner speak of a cider.
 *
 * The card itself is `AfterFermentation.spec.ts`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'

import BatchAsBrewed from '@/components/batch/BatchAsBrewed.vue'
import BatchConditioningPhase from '@/components/batch/BatchConditioningPhase.vue'
import BatchFermentationPhase from '@/components/batch/BatchFermentationPhase.vue'
import KeyFigures from '@/components/dashboard/KeyFigures.vue'
import PackagingCarbonationFields from '@/components/batch/packaging/PackagingCarbonationFields.vue'
import PackagingFinishingNote from '@/components/batch/packaging/PackagingFinishingNote.vue'
import PlanningPhaseHeader from '@/components/batch/planning/PlanningPhaseHeader.vue'
import YeastCard from '@/components/batch/planning/YeastCard.vue'
import type { AsBrewed } from '@/composables/asBrewed'
import { emptyPackagingForm, emptyPackagingRaw } from '@/composables/packagingSheet'
import type { DashboardFigures, FiguresOfType } from '@/composables/useDashboardSummary'
import { REFERMENTATION_CARBONATION_NOTE, type BatchFinishing } from '@/lib/finishing'
import { asBatch } from '../utils/batchFixture'
import { specGlobals } from '../utils/specGlobals'

const WARNING =
  'A fermentable sweetener went in without stabilising: the yeast can start again. A keg ' +
  'carbonates further and the cider dries out; bottles must stay cold, or they can burst.'

const CAMPDEN_ONLY =
  'A fermentable sweetener went in, and this cider was stabilised without sorbate: Campden ' +
  'alone does not stop the yeast, so it can start again. A keg carbonates further and the ' +
  'cider dries out; bottles must stay cold, or they can burst.'

function finishing(over: Partial<BatchFinishing> = {}): BatchFinishing {
  return {
    stabilised: false,
    sorbate: null,
    stabilised_at: null,
    stabilise_wait_until: null,
    back_sweetened: false,
    back_sweetened_at: null,
    gravity_before: null,
    gravity_after: null,
    volume_before_l: 19,
    volume_added_l: 0,
    sweeteners: [],
    fermented_abv: null,
    final_abv: null,
    refermentation_risk: false,
    warning: null,
    priming_warning: null,
    ...over,
  }
}
const SWEETENED = finishing({
  back_sweetened: true,
  back_sweetened_at: '2026-12-21T19:00:00Z',
  gravity_before: 1.0,
  gravity_after: 1.004,
  volume_added_l: 1,
  sweeteners: [{ id: 21, name: 'Apple juice', amount: 1, unit: 'L', fermentable: true }],
  fermented_abv: 6.56,
  final_abv: 6.23,
})

/** The After fermentation card, as a marker that says what it was given. */
const AfterFermentation = {
  props: ['batch', 'readOnly'],
  emits: ['changed', 'steps-changed'],
  template: '<div data-testid="after-fermentation-stub" :data-batch="batch && batch.id" />',
}
/** The tracker, with the two slots the conditioning page fills. */
const FermentationTracker = {
  props: ['batchId', 'phase', 'batch', 'stepsRevision'],
  template:
    '<div data-testid="tracker-stub" :data-steps-revision="String(stepsRevision)">' +
    '<div data-testid="slot-below-header"><slot name="below-header" /></div>' +
    '<div data-testid="slot-setup-extra"><slot name="setup-extra" /></div></div>',
}
const sheetStub = { props: ['open', 'batch'], template: '<div />' }

beforeEach(() => {
  specGlobals.fetch = vi.fn(() =>
    Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(null) })
  )
})
afterEach(() => {
  vi.restoreAllMocks()
})

describe('the Fermentation page', () => {
  const mountPhase = (batch: Record<string, unknown>) =>
    mount(BatchFermentationPhase, {
      props: { batch: asBatch({ id: 7, status: 'fermenting', ...batch }) },
      global: {
        stubs: { FermentationTracker, AfterFermentation, BatchPackagingSheet: sheetStub, Icon: true },
      },
    })

  it('has the After fermentation card for a cider, above "Keg or bottle it"', () => {
    const wrapper = mountPhase({ beverage_type: 'cider' })

    const card = wrapper.get('[data-testid="after-fermentation-stub"]')
    expect(card.attributes('data-batch')).toBe('7')
    const html = wrapper.html()
    expect(html.indexOf('tracker-stub')).toBeLessThan(html.indexOf('after-fermentation-stub'))
    expect(html.indexOf('after-fermentation-stub')).toBeLessThan(html.indexOf('open-packaging-sheet'))
  })

  it('has no such card for a beer, or for a batch with no type', () => {
    expect(mountPhase({ beverage_type: 'beer' }).find('[data-testid="after-fermentation-stub"]').exists()).toBe(false)
    expect(mountPhase({}).find('[data-testid="after-fermentation-stub"]').exists()).toBe(false)
  })

  it('passes a change on: the page reads the batch and its tasks again, the tracker its chart', async () => {
    const wrapper = mountPhase({ beverage_type: 'cider' })
    const card = wrapper.getComponent(AfterFermentation)
    expect(wrapper.get('[data-testid="tracker-stub"]').attributes('data-steps-revision')).toBe('0')

    card.vm.$emit('changed')
    card.vm.$emit('steps-changed')
    await flushPromises()

    expect(wrapper.emitted('refetch')).toHaveLength(1)
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(wrapper.get('[data-testid="tracker-stub"]').attributes('data-steps-revision')).toBe('1')
  })
})

describe('the Conditioning page', () => {
  const mountPhase = (batch: Record<string, unknown>) =>
    mount(BatchConditioningPhase, {
      props: { batch: asBatch({ id: 11, status: 'conditioning', package_type: 'keg', ...batch }) },
      global: {
        stubs: {
          FermentationTracker,
          AfterFermentation,
          BatchPackagingSheet: sheetStub,
          BatchConditioningSheet: sheetStub,
          Icon: true,
        },
      },
    })

  it('has the same card in its Setup view for a cider', () => {
    const wrapper = mountPhase({ beverage_type: 'cider', finishing: finishing() })

    const slot = wrapper.get('[data-testid="slot-setup-extra"]')
    expect(slot.get('[data-testid="after-fermentation-stub"]').attributes('data-batch')).toBe('11')
    // Nothing under the header while nothing is wrong.
    expect(wrapper.get('[data-testid="slot-below-header"]').text()).toBe('')
  })

  it('warns under its header, and says the carbonation estimate cannot be trusted meanwhile', () => {
    const wrapper = mountPhase({
      beverage_type: 'cider',
      finishing: finishing({ refermentation_risk: true, warning: WARNING }),
    })

    const line = wrapper.get('[data-testid="conditioning-refermentation-warning"]')
    expect(wrapper.get('[data-testid="slot-below-header"]').element.contains(line.element)).toBe(true)
    expect(line.text()).toContain(WARNING)
    expect(line.text()).toContain(REFERMENTATION_CARBONATION_NOTE)
    expect(line.text()).toContain('carbonation estimate here is unreliable')
  })

  it('adds nothing to a beer\'s page', () => {
    const wrapper = mountPhase({ beverage_type: 'beer', finishing: null })

    expect(wrapper.get('[data-testid="slot-below-header"]').text()).toBe('')
    expect(wrapper.get('[data-testid="slot-setup-extra"]').html()).not.toContain('after-fermentation')
  })

  it('passes a change on', async () => {
    const wrapper = mountPhase({ beverage_type: 'cider', finishing: finishing() })
    const card = wrapper.getComponent(AfterFermentation)

    card.vm.$emit('changed')
    card.vm.$emit('steps-changed')
    await flushPromises()

    expect(wrapper.emitted('refetch')).toHaveLength(1)
    expect(wrapper.emitted('steps-changed')).toHaveLength(1)
    expect(wrapper.get('[data-testid="tracker-stub"]').attributes('data-steps-revision')).toBe('1')
  })
})

describe('the packaging sheet\'s note', () => {
  const mountNote = (
    given: BatchFinishing | null,
    raw: Record<string, unknown> = {},
    measuredOg: number | null = 1.05
  ) =>
    mount(PackagingFinishingNote, {
      props: { finishing: given, raw: { ...emptyPackagingRaw(), ...raw } as never, measuredOg },
      global: { stubs: { Icon: true } },
    })
  const said = (wrapper: ReturnType<typeof mountNote>, testId: string) =>
    wrapper.get(`[data-testid="${testId}"]`).text().replace(/\s+/g, ' ').trim()

  it('is nothing for a beer, and nothing for a cider with nothing to say', () => {
    expect(mountNote(null).html()).toBe('<!--v-if-->')
    expect(mountNote(finishing()).html()).toBe('<!--v-if-->')
  })

  it("says which ABV will be stored for a back-sweetened cider: the server's, for the batch's OG", () => {
    const wrapper = mountNote(SWEETENED, { measured_og: '1.050' })

    const note = said(wrapper, 'packaging-final-abv')
    expect(note).toContain('the fermentation made 6.6 %')
    expect(note).toContain('a final ABV of 6.2 %')
    expect(note).toContain('Leave the ABV box empty and that is what is stored')
    expect(wrapper.find('[data-testid="packaging-refermentation-warning"]').exists()).toBe(false)
  })

  it('says a figure in the ABV box is stored as it is, and empties the box when asked', async () => {
    // Packaged before it was sweetened: the box comes back with the old ABV, every decimal of it.
    const raw = reactive({ ...emptyPackagingRaw(), measured_og: 1.05, measured_abv: 6.562500000000006 })
    const wrapper = mount(PackagingFinishingNote, {
      props: { finishing: SWEETENED, raw: raw as never, measuredOg: 1.05 },
      global: { stubs: { Icon: true } },
    })

    expect(said(wrapper, 'packaging-final-abv')).toContain('holds 6.56 %, and that is stored as it is')
    await wrapper.get('[data-testid="packaging-final-abv-clear"]').trigger('click')

    expect(raw.measured_abv).toBe('')
    expect(said(wrapper, 'packaging-final-abv')).toContain('Leave the ABV box empty and that is what is stored')
    expect(wrapper.find('[data-testid="packaging-final-abv-clear"]').exists()).toBe(false)
  })

  it('works nothing out itself when another OG is typed: the save does', () => {
    const wrapper = mountNote(SWEETENED, { measured_og: '1.060' })

    expect(wrapper.find('[data-testid="packaging-final-abv"]').exists()).toBe(false)
    const note = said(wrapper, 'packaging-final-abv-on-save')
    expect(note).toContain('the save works out its final ABV')
    expect(note).toContain('the gravity before sweetening (1.000)')
    expect(note).not.toContain('%')
  })

  it('says the same for a batch that has no OG stored yet', () => {
    const wrapper = mountNote(
      { ...SWEETENED, fermented_abv: null, final_abv: null },
      { measured_og: '1.050' },
      null
    )

    expect(said(wrapper, 'packaging-final-abv-on-save')).toContain('from the OG above')
  })

  it('says what is missing when the final ABV cannot be worked out', () => {
    const wrapper = mountNote(finishing({ back_sweetened: true }), { measured_og: '1.050' })

    expect(said(wrapper, 'packaging-final-abv-missing')).toContain('the gravity before sweetening')
    expect(mountNote(SWEETENED, { measured_og: '' }).find('[data-testid="packaging-final-abv-missing"]').exists()).toBe(true)
  })

  it('carries the warning, before the save', () => {
    const wrapper = mountNote(finishing({ refermentation_risk: true, warning: WARNING }))

    expect(said(wrapper, 'packaging-refermentation-warning')).toBe(WARNING)
  })

  it('carries the warning of a cider stabilised with Campden alone, and does not call it stabilised', () => {
    const wrapper = mountNote(
      { ...SWEETENED, stabilised: true, sorbate: false, refermentation_risk: true, warning: CAMPDEN_ONLY },
      { measured_og: '1.050' }
    )

    expect(said(wrapper, 'packaging-refermentation-warning')).toBe(CAMPDEN_ONLY)
    expect(said(wrapper, 'packaging-final-abv')).toContain(
      'This cider was back-sweetened and stabilised without sorbate:'
    )
    const stabilised = mountNote({ ...SWEETENED, stabilised: true, sorbate: true }, { measured_og: '1.050' })
    expect(said(stabilised, 'packaging-final-abv')).toContain('This cider was back-sweetened and stabilised:')
  })
})

describe('the packaging sheet\'s carbonation choice', () => {
  const NOT_FROM_SUGAR =
    'This cider was stabilised: with sorbate in it the yeast cannot multiply, so priming sugar ' +
    'will not carbonate it. Force-carbonate it in a keg, or leave it still.'
  const mountFields = (primingWarning: string | null | undefined) => {
    const form = reactive(emptyPackagingForm())
    const wrapper = mount(PackagingCarbonationFields, {
      props: {
        form, raw: reactive(emptyPackagingRaw()), co2Volumes: null, co2Error: null, co2Loading: false,
        primingWarning,
      },
      global: { stubs: { Icon: true } },
    })
    return { wrapper, form }
  }
  const warning = (wrapper: ReturnType<typeof mountFields>['wrapper']) =>
    wrapper.find('[data-testid="packaging-priming-warning"]')

  it('says what priming would do to this cider, while priming is the choice', async () => {
    const { wrapper } = mountFields(NOT_FROM_SUGAR)

    // Nothing chosen yet: nothing said.
    expect(warning(wrapper).exists()).toBe(false)
    await wrapper.get('[data-testid="packaging-method-priming"]').trigger('click')
    expect(warning(wrapper).text()).toBe(NOT_FROM_SUGAR)
    expect(warning(wrapper).attributes('role')).toBe('alert')
    // The two it suggests instead: on gas, or still.
    await wrapper.get('[data-testid="packaging-method-forced"]').trigger('click')
    expect(warning(wrapper).exists()).toBe(false)
    await wrapper.get('[data-testid="packaging-method-none"]').trigger('click')
    expect(warning(wrapper).exists()).toBe(false)
  })

  it('says nothing for a beer, or for a cider priming does no harm to', async () => {
    for (const nothing of [undefined, null]) {
      const { wrapper } = mountFields(nothing)
      await wrapper.get('[data-testid="packaging-method-priming"]').trigger('click')
      expect(warning(wrapper).exists()).toBe(false)
    }
  })
})

describe('the results', () => {
  const fig = (key: string, label: string, unit: string, value: number) =>
    ({ key, label, unit, value, planned: null, status: 'measured', note: null }) as never
  const AS_BREWED: AsBrewed = {
    basis: null,
    figures: [
      fig('og', 'Original gravity', '', 1.05),
      fig('fg', 'Final gravity', '', 1.004),
      fig('abv_fermented', 'Fermented ABV', '%', 6.56),
      fig('abv', 'Final ABV', '%', 6.23),
    ],
  }
  const stubs = {
    Card: { template: '<div><slot /></div>' },
    CardHeader: { template: '<div><slot /></div>' },
    CardTitle: { template: '<div><slot /></div>' },
    CardDescription: { template: '<div><slot /></div>' },
    CardContent: { template: '<div><slot /></div>' },
    Icon: true,
  }
  const mountCard = (given: BatchFinishing | null) =>
    mount(BatchAsBrewed, { props: { asBrewed: AS_BREWED, finishing: given }, global: { stubs } })

  it('name the fermented and the final ABV, and say the cider was stabilised and sweetened', () => {
    const wrapper = mountCard({ ...SWEETENED, stabilised: true, stabilised_at: '2026-12-20T17:30:00Z' })

    expect(wrapper.get('[data-testid="as-brewed-abv_fermented"]').text()).toContain('Fermented ABV')
    expect(wrapper.get('[data-testid="as-brewed-abv_fermented"]').text()).toContain('6.6 %')
    expect(wrapper.get('[data-testid="as-brewed-abv"]').text()).toContain('Final ABV')
    expect(wrapper.get('[data-testid="as-brewed-abv"]').text()).toContain('6.2 %')
    expect(wrapper.get('[data-testid="as-brewed-stabilised"]').text()).toMatch(/^Stabilised\s*Sun 20 Dec, 17:30$/)
    expect(wrapper.get('[data-testid="as-brewed-back-sweetened"]').text()).toContain('1 L Apple juice')
  })

  it('say when it was stabilised without sorbate', () => {
    const wrapper = mountCard({
      ...SWEETENED, stabilised: true, sorbate: false, stabilised_at: '2026-12-20T17:30:00Z',
    })

    expect(wrapper.get('[data-testid="as-brewed-stabilised"]').text()).toMatch(
      /^Stabilised\s*Sun 20 Dec, 17:30, without sorbate$/
    )
  })

  it('say "no" for a cider that was neither', () => {
    const wrapper = mountCard(finishing())

    expect(wrapper.get('[data-testid="as-brewed-stabilised"]').text()).toMatch(/^Stabilised\s*no$/)
    expect(wrapper.get('[data-testid="as-brewed-back-sweetened"]').text()).toMatch(/^Back-sweetened\s*no$/)
  })

  it('have no such line for a beer', () => {
    expect(mountCard(null).find('[data-testid="as-brewed-finishing"]').exists()).toBe(false)
  })
})

describe('the dashboard\'s key figures', () => {
  const empty = { sample_size: 0, mean_delta: null, last_planned: null, last_actual: null }
  const figures = (over: Partial<DashboardFigures> = {}): DashboardFigures => ({
    year: 2026,
    litres_ytd: 58,
    batches_ytd: 3,
    litres_by_month: Array(12).fill(0),
    next_ready: null,
    og: { sample_size: 3, mean_delta: -0.001, last_planned: 1.05, last_actual: 1.049 },
    fg: empty,
    volume: empty,
    attenuation: { sample_size: 3, mean_pct: 88 },
    efficiency: { sample_size: 1, mean_pct: 72, source: 'measured' },
    stock: {
      total_items: 5, total_value: 10, low_stock_count: 0, expiring_soon_count: 0,
      shopping_count: 0, shopping_estimated_cost: null,
    },
    ...over,
  })
  const ofType = (over: Partial<FiguresOfType>): FiguresOfType => ({
    beverage_type: 'beer', label: 'Beer', litres_ytd: 20, batches_ytd: 1,
    og: empty, fg: empty, volume: empty, attenuation: { sample_size: 0, mean_pct: null },
    ...over,
  })
  const BY_TYPE = [
    ofType({
      og: { sample_size: 1, mean_delta: -0.002, last_planned: 1.05, last_actual: 1.048 },
      attenuation: { sample_size: 1, mean_pct: 78 },
    }),
    ofType({
      beverage_type: 'cider', label: 'Cider', litres_ytd: 38, batches_ytd: 2,
      og: { sample_size: 2, mean_delta: 0.001, last_planned: 1.05, last_actual: 1.051 },
      attenuation: { sample_size: 2, mean_pct: 100 },
    }),
  ]
  const mountFigures = (given: DashboardFigures) =>
    mount(KeyFigures, { props: { figures: given }, global: { stubs: { Icon: true } } })
  const said = (wrapper: ReturnType<typeof mountFigures>, testId: string) =>
    wrapper.get(`[data-testid="${testId}"]`).text().replace(/\s+/g, ' ').trim()

  it('are one set of figures while one type has been brewed, as before', () => {
    for (const given of [figures(), figures({ by_type: [] })]) {
      const wrapper = mountFigures(given)
      expect(said(wrapper, 'figure-targets')).toContain('88% · 3 batches')
      expect(wrapper.find('[data-testid="figure-litres-by-type"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="figure-targets-beer"]').exists()).toBe(false)
      expect(wrapper.text()).toContain('Next beer ready')
    }
  })

  it('are split by type once there are two, each with its own sample', () => {
    const wrapper = mountFigures(figures({ by_type: BY_TYPE }))

    expect(said(wrapper, 'figure-litres-by-type')).toBe('Beer 20 L (1) · Cider 38 L (2)')
    expect(wrapper.find('[data-testid="figure-targets"]').exists()).toBe(false)
    const beer = said(wrapper, 'figure-targets-beer')
    expect(beer).toContain('−0.002 vs plan · 1 batch')
    expect(beer).toContain('78% · 1 batch')
    const cider = said(wrapper, 'figure-targets-cider')
    expect(cider).toContain('+0.001 vs plan · 2 batches')
    expect(cider).toContain('100% · 2 batches')
  })

  it('keep the efficiency with the beer: a cider has no brewhouse', () => {
    const wrapper = mountFigures(figures({ by_type: BY_TYPE }))

    expect(said(wrapper, 'figure-targets-beer')).toContain('Efficiency72%')
    expect(said(wrapper, 'figure-targets-cider')).not.toContain('Efficiency')
    expect(wrapper.findAll('[data-testid="figure-efficiency"]')).toHaveLength(1)
  })

  it('name the next batch ready by what it is', () => {
    const next = { batch_id: 9, batch_name: 'Dry House Cider #1', date: '2026-12-30', days_until: 8 }
    expect(mountFigures(figures({ next_ready: { ...next, beverage_type: 'cider' } })).text()).toContain('Next cider ready')
    expect(mountFigures(figures({ next_ready: { ...next, beverage_type: 'beer' } })).text()).toContain('Next beer ready')
    // An older server sends no type: a beer, as before.
    expect(mountFigures(figures({ next_ready: next })).text()).toContain('Next beer ready')
  })
})

describe('the planning page', () => {
  const dialogStubs = {
    Dialog: { template: '<div />' },
    DropdownMenu: { template: '<div><slot /></div>' },
    DropdownMenuTrigger: { template: '<div><slot /></div>' },
    DropdownMenuContent: { template: '<div><slot /></div>' },
    DropdownMenuLabel: { template: '<div><slot /></div>' },
    DropdownMenuSeparator: { template: '<hr />' },
    Icon: true,
  }
  const YEASTS = [{ id: 5, name: 'Cider yeast (M02)', type: 'Wine', form: 'Dry', attenuation: 100 }]
  const mountYeast = (beverageType: string | undefined) =>
    mount(YeastCard, {
      props: {
        batch: asBatch({ id: 4, beverage_type: beverageType, inventory_yeasts: YEASTS }),
        batchSize: 19,
        og: 1.05,
      },
      global: { stubs: dialogStubs },
    })

  it('gives a cider a line about its yeast in place of the pitch-rate calculator', () => {
    const wrapper = mountYeast('cider')

    expect(wrapper.get('[data-testid="yeast-pitching-note"]').text()).toContain('One sachet of cider or wine yeast')
    expect(wrapper.find('[data-testid="yeast-pitch-summary"]').exists()).toBe(false)
    for (const beer of ['Pitch Rate', 'Cells Needed', 'Packages Needed', 'Calculator']) {
      expect(wrapper.text()).not.toContain(beer)
    }
    // The yeast itself is still there.
    expect(wrapper.text()).toContain('Cider yeast (M02)')
  })

  it('keeps the calculator for a beer, and for a batch with no type', () => {
    for (const type of ['beer', undefined]) {
      const wrapper = mountYeast(type)
      expect(wrapper.find('[data-testid="yeast-pitching-note"]').exists()).toBe(false)
      const summary = wrapper.get('[data-testid="yeast-pitch-summary"]').text()
      expect(summary).toContain('Pitch Rate')
      expect(summary).toContain('Packages Needed')
      expect(wrapper.text()).toContain('Calculator')
    }
  })

  const banner = (status: string, beverageType?: string) =>
    mount(PlanningPhaseHeader, {
      props: { status: status as never, beverageType },
      global: { stubs: { Icon: true } },
    }).text().replace(/\s+/g, ' ')

  it('says a cider is on its must day, and leaves the other phases as they read', () => {
    expect(banner('brewing', 'cider')).toContain('This batch is already on its must day —')
    expect(banner('brewing', 'cider')).toContain('Back to Must day')
    expect(banner('fermenting', 'cider')).toContain('This batch is already in Fermentation —')
  })

  it('reads as it did for a beer', () => {
    expect(banner('brewing', 'beer')).toContain('This batch is already in Brew Day —')
    expect(banner('brewing')).toContain('This batch is already in Brew Day —')
    expect(banner('conditioning', 'beer')).toContain('This batch is already in Conditioning —')
  })
})
