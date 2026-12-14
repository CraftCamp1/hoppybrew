/**
 * The beer as brewed (owner, 9 Dec 2026: "expected abv, bitterness and more
 * based on how it actually went with the brew").
 *
 * What these hold down:
 *  1. The fermentation strip carries the as-brewed KPIs, an expected figure
 *     marked ≈, a measured one not, and nothing for a figure with no value.
 *  2. The results card sets each figure against the recipe, and a figure the
 *     measurements cannot support reads "not recorded" -- never the recipe's.
 *  3. The complete phase shows it, as part of the results at the end.
 */
import { describe, it, expect } from 'vitest'
import { asBatch } from '../utils/batchFixture'
import { mount } from '@vue/test-utils'
import FermentationStatusStrip from '@/components/batch/FermentationStatusStrip.vue'
import BatchAsBrewed from '@/components/batch/BatchAsBrewed.vue'
import BatchCompletedPhase from '@/components/batch/BatchCompletedPhase.vue'
import { asBrewedKpis, asBrewedRows, formatFigure, type AsBrewed } from '@/composables/asBrewed'

const fig = (key: string, label: string, unit: string, value: number | null, planned: number | null, status: string, note: string | null = null) =>
  ({ key, label, unit, value, planned, status, note }) as any

const AS_BREWED: AsBrewed = {
  basis: 'fermenter',
  figures: [
    fig('og', 'Original gravity', '', 1.06, 1.05, 'measured'),
    fig('fg', 'Final gravity', '', 1.012, 1.01, 'expected', "At the recipe's attenuation."),
    fig('abv', 'ABV', '%', 6.3, 5.3, 'expected'),
    fig('attenuation', 'Apparent attenuation', '%', 80, 80, 'expected'),
    fig('ibu', 'Bitterness', 'IBU', 44.1, 40, 'expected', 'For the volume into the fermenter against the batch size.'),
    fig('colour', 'Colour', 'EBC', null, 12, 'not_recorded'),
    fig('bu_gu', 'BU:GU', '', 0.73, 0.8, 'expected'),
  ],
}

const stubs = {
  Card: { template: '<div><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  AlertDialog: { template: '<div><slot /></div>' },
  AlertDialogContent: { template: '<div><slot /></div>' },
  AlertDialogHeader: { template: '<div><slot /></div>' },
  AlertDialogTitle: { template: '<h2><slot /></h2>' },
  AlertDialogDescription: { template: '<p><slot /></p>' },
  AlertDialogFooter: { template: '<div><slot /></div>' },
  BatchTasteSheet: true,
  BatchBrewVolumesSheet: true,
  Icon: true,
}

describe('as-brewed formatting', () => {
  it('formats each figure with its unit and precision', () => {
    expect(formatFigure('og', 1.06)).toBe('1.060')
    expect(formatFigure('abv', 6.31, '%')).toBe('6.3 %')
    expect(formatFigure('ibu', 44.1, 'IBU')).toBe('44 IBU')
    expect(formatFigure('ibu', null, 'IBU')).toBeNull()
  })

  it('gives the change against the recipe, and none when they agree', () => {
    const rows = Object.fromEntries(asBrewedRows(AS_BREWED).map((r) => [r.key, r]))
    expect(rows.og.change).toBe('+0.010')
    expect(rows.abv.change).toBe('+1.0 %')
    expect(rows.bu_gu.change).toBe('−0.07')
    expect(rows.attenuation.change).toBeNull()
    expect(rows.colour.value).toBeNull()
  })

  it('keeps only the KPIs that have a value', () => {
    expect(asBrewedKpis(AS_BREWED).map((k) => k.key)).toEqual(['og', 'fg', 'abv', 'ibu'])
    expect(asBrewedKpis(null)).toEqual([])
  })
})

describe('the fermentation strip', () => {
  const mountStrip = (asBrewed: AsBrewed | null) =>
    mount(FermentationStatusStrip, {
      props: { plan: null, sources: [], colors: {}, asBrewed },
      global: { stubs: { Icon: true } },
    })

  it('shows where the beer started and where it is heading', () => {
    const wrapper = mountStrip(AS_BREWED)
    const og = wrapper.get('[data-testid="strip-kpi-og"]')
    expect(og.text()).toBe('OG 1.060')
    expect(og.attributes('data-status')).toBe('measured')
    const abv = wrapper.get('[data-testid="strip-kpi-abv"]')
    expect(abv.text()).toBe('ABV ≈6.3 %')
    expect(abv.attributes('title')).toContain('the recipe planned 5.3 %')
    expect(wrapper.get('[data-testid="strip-kpi-ibu"]').text()).toBe('≈44 IBU')
    expect(wrapper.find('[data-testid="strip-kpi-colour"]').exists()).toBe(false)
  })

  it('has no KPI group without figures', () => {
    expect(mountStrip(null).find('[data-testid="strip-as-brewed"]').exists()).toBe(false)
  })
})

describe('the as-brewed results card', () => {
  it('sets each figure against the recipe', () => {
    const wrapper = mount(BatchAsBrewed, { props: { asBrewed: AS_BREWED }, global: { stubs } })
    const abv = wrapper.get('[data-testid="as-brewed-abv"]')
    expect(abv.text()).toContain('5.3 %')
    expect(abv.text()).toContain('≈ 6.3 %')
    expect(abv.text()).toContain('+1.0 %')
    const colour = wrapper.get('[data-testid="as-brewed-colour"]')
    expect(colour.text()).toContain('not recorded')
    expect(colour.text()).toContain('12 EBC')
  })

  it('is absent when nothing was measured', () => {
    const empty: AsBrewed = { basis: null, figures: AS_BREWED.figures.map((f) => ({ ...f, value: null as number | null, status: 'not_recorded' })) }
    const wrapper = mount(BatchAsBrewed, { props: { asBrewed: empty }, global: { stubs } })
    expect(wrapper.find('[data-testid="as-brewed"]').exists()).toBe(false)
  })

  it('is part of the results in the complete phase', () => {
    const wrapper = mount(BatchCompletedPhase, {
      props: {
        batch: asBatch({ id: 7, batch_name: 'Done', status: 'complete', as_brewed: AS_BREWED, brew_losses: null }),
        history: [],
      },
      global: { stubs },
    })
    expect(wrapper.find('[data-testid="as-brewed"]').exists()).toBe(true)
    // Nothing recorded on this batch: the wort card is there, folded.
    expect(wrapper.find('[data-testid="brew-volumes"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="brew-volumes-toggle"]').attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[data-testid="packaging-record"]').exists()).toBe(true)
  })
})

describe('the wort card in the results', () => {
  it('is open when volumes were recorded', () => {
    localStorage.clear()
    const wrapper = mount(BatchCompletedPhase, {
      props: {
        batch: asBatch({ id: 8, batch_name: 'Done', status: 'complete', as_brewed: AS_BREWED, brew_losses: null, fermenter_volume_l: 21 }),
        history: [],
      },
      global: { stubs },
    })
    expect(wrapper.find('[data-testid="brew-volumes-toggle"]').exists()).toBe(false)
  })
})
