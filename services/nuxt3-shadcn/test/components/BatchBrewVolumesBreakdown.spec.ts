/**
 * The batch page's "Where the wort went" card, round 6 (#457): the time and
 * gravity beside each volume, the parts inside a step, and "Where it went" --
 * every litre of the water in, as a share of it, down to the keg. The figures
 * are the backend's worked example (test_brew_losses_breakdown.py).
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import BatchBrewVolumes from '@/components/batch/BatchBrewVolumes.vue'
import BatchBrewVolumesSheet from '@/components/batch/BatchBrewVolumesSheet.vue'
import type { BrewLosses, BrewLossStep, WhereItWentRow } from '@/composables/brewVolumes'

const stubs = {
  Button: { template: '<button v-bind="$attrs"><slot /></button>' },
  Card: { template: '<div v-bind="$attrs"><slot /></div>' },
  CardHeader: { template: '<div><slot /></div>' },
  CardTitle: { template: '<div><slot /></div>' },
  CardDescription: { template: '<div v-bind="$attrs"><slot /></div>' },
  CardContent: { template: '<div><slot /></div>' },
  BatchBrewVolumesSheet: true,
  Icon: true,
}

const recorded = (key: BrewLossStep['key'], from: string, to: string, over: Partial<BrewLossStep>): BrewLossStep => ({
  key,
  label: key,
  from_volume: from,
  to_volume: to,
  status: 'recorded',
  loss_l: null,
  loss_pct: null,
  gain_l: null,
  missing: [],
  rate_l_per_h: null,
  rate_pct_per_h: null,
  parts: [],
  ...over,
})

const part = (key: string, label: string, loss_l: number, loss_pct: number) => ({
  key, label, status: 'recorded' as const, loss_l, loss_pct, excess_l: null,
})

const row = (key: string, label: string, litres: number, pct: number): WhereItWentRow => ({
  key, label, steps: [key.split('.')[0]], status: 'recorded', litres, pct,
  gain_l: null, excess_l: null, merged_over: [],
})

const LOSSES: BrewLosses = {
  steps: [
    recorded('mash', 'water_in', 'pre_boil', {
      loss_l: 6.5, loss_pct: 18.1,
      parts: [
        part('spilled', 'Spilled (lifting the mash basket)', 0.5, 1.4),
        part('rest', 'Grain absorption and mash tun deadspace', 6, 16.7),
      ],
    }),
    recorded('boil', 'pre_boil', 'post_boil', { loss_l: 4, loss_pct: 13.6, rate_l_per_h: 4, rate_pct_per_h: 13.6 }),
    recorded('kettle', 'post_boil', 'fermenter', {
      loss_l: 2.5, loss_pct: 9.8,
      parts: [
        part('kettle_left', 'Left in the kettle (trub and hops)', 1.5, 5.9),
        part('rest', 'Chiller, hoses and transfer', 1, 3.9),
      ],
    }),
    recorded('ferment', 'fermenter', 'packaged', { loss_l: 2, loss_pct: 8.7 }),
  ],
  boil_minutes: 60,
  mash_efficiency: { status: 'recorded', pct: 88.4, implausible_pct: null, missing: [], basis: 'pre_boil_gravity' },
  brewhouse_efficiency: { status: 'recorded', pct: 77.9, implausible_pct: null, missing: [], basis: 'og_fermenter' },
  planned_efficiency_pct: 75,
  where_it_went: {
    status: 'recorded',
    start: { volume: 'water_in', litres: 36, pct: null },
    end: { volume: 'packaged', litres: 21, pct: 58.3 },
    rows: [
      row('mash.spilled', 'Spilled (lifting the mash basket)', 0.5, 1.4),
      row('mash.rest', 'Grain absorption and mash tun deadspace', 6, 16.7),
      row('boil.rest', 'Evaporation', 4, 11.1),
      row('kettle.kettle_left', 'Left in the kettle (trub and hops)', 1.5, 4.2),
      row('kettle.rest', 'Chiller, hoses and transfer', 1, 2.8),
      row('ferment.rest', 'Fermenter sludge and transfer', 2, 5.6),
    ],
  },
}

const DAY = {
  id: 7,
  status: 'complete',
  water_in_volume_l: 36,
  pre_boil_volume_l: 29.5,
  post_boil_volume_l: 25.5,
  fermenter_volume_l: 23,
  packaged_volume_l: 21,
  pre_boil_gravity: 1.046,
  measured_og: 1.052,
  packaging_date: '2027-01-10',
  brew_day_state: { volumesRecordedAt: { pre_boil_volume_l: '2026-12-06T10:05:00Z' } },
  brew_losses: LOSSES,
}

const mountCard = (batch: Record<string, unknown>) =>
  mount(BatchBrewVolumes, { props: { batch }, global: { stubs } })

describe('BatchBrewVolumes: where the liquid went', () => {
  it('shows when a volume was recorded and the gravity taken with it', () => {
    const wrapper = mountCard(DAY)

    expect(wrapper.find('[data-testid="brew-volume-time-pre_boil_volume_l"]').text()).toMatch(/^at \d\d:05$/)
    expect(wrapper.find('[data-testid="brew-volume-time-packaged_volume_l"]').text()).toBe('on 10 Jan')
    // Typed in later on the batch page: nobody knows when, so no time.
    expect(wrapper.find('[data-testid="brew-volume-time-water_in_volume_l"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="brew-volume-pre_boil_volume_l"]').text()).toContain('SG 1.046')
    expect(wrapper.find('[data-testid="brew-volume-fermenter_volume_l"]').text()).toContain('SG 1.052')
  })

  it('lists the parts of a step that had something measured inside it', () => {
    const wrapper = mountCard(DAY)

    const kettle = wrapper.find('[data-testid="brew-loss-parts-kettle"]').text()
    expect(kettle).toContain('Left in the kettle (trub and hops)')
    expect(kettle).toContain('1.5 L')
    expect(wrapper.find('[data-testid="brew-loss-kettle"]').text()).toContain('Lost between the kettle and the fermenter')
    expect(kettle).toContain('Chiller, hoses and transfer')
    expect(wrapper.find('[data-testid="brew-loss-parts-mash"]').text()).toContain('Spilled')
    // A step that is one part has no list.
    expect(wrapper.find('[data-testid="brew-loss-parts-ferment"]').exists()).toBe(false)
  })

  it('accounts for every litre of the water in, down to the keg', () => {
    const wrapper = mountCard(DAY)
    const went = wrapper.find('[data-testid="brew-where-it-went"]')

    expect(went.text()).toContain('36 L of water in')
    expect(went.find('[data-testid="brew-went-boil.rest"]').text()).toContain('4 L · 11.1 %')
    expect(went.find('[data-testid="brew-went-end"]').text()).toContain('Packaged')
    expect(went.find('[data-testid="brew-went-end"]').text()).toContain('21 L · 58.3 %')
    // Each bar is as wide as its share.
    const bar = went.find('[data-testid="brew-went-mash.rest"] .bg-sky-500')
    expect(bar.attributes('style')).toContain('width: 16.7%')
  })

  it('says which measurement each efficiency came from', () => {
    const text = mountCard(DAY).find('[data-testid="brew-efficiency"]').text()
    expect(text).toContain('From the pre-boil gravity and volume')
    expect(text).toContain('From the OG and the volume into the fermenter')
  })

  it('has no breakdown until two volumes are recorded', () => {
    const wrapper = mountCard({
      ...DAY,
      brew_losses: { ...LOSSES, where_it_went: { status: 'not_recorded', start: null, end: null, rows: [] } },
    })
    expect(wrapper.find('[data-testid="brew-where-it-went"]').exists()).toBe(false)
  })
})

describe('BatchBrewVolumesSheet: inside the steps', () => {
  const sheetStubs = {
    AlertDialog: { template: '<div><slot /></div>' },
    AlertDialogContent: { template: '<div><slot /></div>' },
    AlertDialogHeader: { template: '<div><slot /></div>' },
    AlertDialogTitle: { template: '<h2><slot /></h2>' },
    AlertDialogDescription: { template: '<p><slot /></p>' },
    AlertDialogFooter: { template: '<div><slot /></div>' },
    Icon: true,
  }

  it('pre-fills the parts, the spill step and the gravities', () => {
    const wrapper = mount(BatchBrewVolumesSheet, {
      props: {
        open: true,
        batch: { ...DAY, kettle_left_volume_l: 1.5, spilled_volume_l: 0.8, spilled_step: 'boil' },
      },
      global: { stubs: sheetStubs },
    })
    const value = (key: string) =>
      (wrapper.find(`[data-testid="volume-${key}"]`).element as HTMLInputElement).value

    expect(value('kettle_left_volume_l')).toBe('1.5')
    expect(value('spilled_volume_l')).toBe('0.8')
    expect(value('fermenter_left_volume_l')).toBe('')
    expect(value('pre_boil_gravity')).toBe('1.046')
    expect(value('spilled_step')).toBe('boil')
    expect(wrapper.text()).toContain('Inside the steps (optional)')
  })
})
