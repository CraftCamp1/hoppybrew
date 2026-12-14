import { describe, expect, it } from 'vitest'

import {
  buildVolumesPayload,
  describeMissing,
  efficiencyRows,
  equipmentMeasuredRows,
  formatLitres,
  hasAnyVolume,
  hasEquipmentMeasurements,
  lossRows,
  parseVolumeInput,
  toVolumeInput,
  volumeChain,
  type BrewLosses,
  type BrewLossStep,
} from '@/composables/brewVolumes'

const step = (over: Partial<BrewLossStep>): BrewLossStep => ({
  key: 'mash',
  label: 'Grain absorption and mash tun deadspace',
  from_volume: 'water_in',
  to_volume: 'pre_boil',
  status: 'recorded',
  loss_l: null,
  loss_pct: null,
  gain_l: null,
  missing: [],
  rate_l_per_h: null,
  rate_pct_per_h: null,
  ...over,
})

/** A brew day as the API returns it: two losses, a gap and a gain. */
const LOSSES: BrewLosses = {
  steps: [
    step({ loss_l: 6.5, loss_pct: 18.1 }),
    step({
      key: 'boil',
      label: 'Evaporation',
      from_volume: 'pre_boil',
      to_volume: 'post_boil',
      loss_l: 4,
      loss_pct: 13.6,
      rate_l_per_h: 2.67,
      rate_pct_per_h: 9,
    }),
    step({
      key: 'kettle',
      label: 'Trub, chiller and hoses',
      from_volume: 'post_boil',
      to_volume: 'fermenter',
      status: 'not_recorded',
      missing: ['fermenter_volume_l'],
    }),
    step({
      key: 'ferment',
      label: 'Fermenter sludge and transfer',
      from_volume: 'fermenter',
      to_volume: 'packaged',
      status: 'inconsistent',
      gain_l: 1.5,
    }),
  ],
  boil_minutes: 90,
  mash_efficiency: { status: 'recorded', pct: 78.44, implausible_pct: null, missing: [] },
  brewhouse_efficiency: {
    status: 'not_recorded',
    pct: null,
    implausible_pct: null,
    missing: ['measured_og', 'fermenter_volume_l'],
  },
  planned_efficiency_pct: 75,
}

describe('parseVolumeInput', () => {
  it('reads a point or a comma as the decimal separator', () => {
    expect(parseVolumeInput('23.5')).toEqual({ state: 'valid', value: 23.5 })
    expect(parseVolumeInput('23,5')).toEqual({ state: 'valid', value: 23.5 })
    expect(parseVolumeInput(' 29,75 ')).toEqual({ state: 'valid', value: 29.75 })
    expect(parseVolumeInput(',5')).toEqual({ state: 'valid', value: 0.5 })
  })

  it('is empty for an empty box, never 0', () => {
    expect(parseVolumeInput('')).toEqual({ state: 'empty' })
    expect(parseVolumeInput('   ')).toEqual({ state: 'empty' })
    expect(parseVolumeInput(null)).toEqual({ state: 'empty' })
  })

  it.each(['0', '0,0', '-2', '\u22122', '1.200,5', '1,2,3', 'abc', '23 L', '2000.5'])(
    'refuses %s with a reason',
    (typed) => {
      const parsed = parseVolumeInput(typed)
      expect(parsed.state).toBe('invalid')
      expect(parsed.state === 'invalid' && parsed.reason.length > 0).toBe(true)
    }
  )
})

describe('buildVolumesPayload', () => {
  it('sends all four, with an empty box as null', () => {
    const { payload, errors } = buildVolumesPayload({
      water_in_volume_l: '36',
      pre_boil_volume_l: '29,5',
      post_boil_volume_l: '',
      fermenter_volume_l: '23.0',
    })

    expect(errors).toEqual({})
    expect(payload).toEqual({
      water_in_volume_l: 36,
      pre_boil_volume_l: 29.5,
      post_boil_volume_l: null,
      fermenter_volume_l: 23,
    })
  })

  it('sends nothing while any box is not a volume, and says which', () => {
    const { payload, errors } = buildVolumesPayload({
      water_in_volume_l: '36',
      pre_boil_volume_l: '0',
      post_boil_volume_l: 'lots',
      fermenter_volume_l: '',
    })

    expect(payload).toBeNull()
    expect(Object.keys(errors).sort()).toEqual(['post_boil_volume_l', 'pre_boil_volume_l'])
  })
})

describe('toVolumeInput and formatLitres', () => {
  it('shows null as an empty box and as nothing, never as 0', () => {
    expect(toVolumeInput(null)).toBe('')
    expect(toVolumeInput(undefined)).toBe('')
    expect(toVolumeInput(23.5)).toBe('23.5')
    expect(formatLitres(null)).toBeNull()
    expect(formatLitres(23)).toBe('23 L')
    expect(formatLitres(6.499999)).toBe('6.5 L')
  })
})

describe('lossRows', () => {
  const rows = lossRows(LOSSES)

  it('labels each loss step to step', () => {
    expect(rows.map((r) => r.span)).toEqual([
      'Water in \u2192 Pre-boil',
      'Pre-boil \u2192 Post-boil',
      'Post-boil \u2192 Fermenter',
      'Fermenter \u2192 Packaged',
    ])
  })

  it('gives a recorded loss in litres and as a share', () => {
    expect(rows[0].amount).toBe('6.5 L')
    expect(rows[0].share).toBe('18.1 % of water in')
    expect(rows[0].note).toBeNull()
  })

  it('gives the evaporation rate per hour on the boil', () => {
    expect(rows[1].rate).toBe('2.67 L/h, 9.0 %/h over 90 min')
  })

  it('says what a gap needs instead of showing 0', () => {
    expect(rows[2].amount).toBeNull()
    expect(rows[2].note).toBe('Needs the volume into the fermenter.')
  })

  it('warns about a gain instead of showing a negative loss', () => {
    expect(rows[3].amount).toBeNull()
    expect(rows[3].note).toContain('Packaged is 1.5 L more than fermenter')
    expect(rows[3].note).toContain('water was added and not recorded')
    expect(rows[3].note).not.toMatch(/-\s?1\.5/)
  })

  it('explains a boil with no rate', () => {
    const noLength = lossRows({
      ...LOSSES,
      boil_minutes: null,
      steps: [step({ key: 'boil', label: 'Evaporation', from_volume: 'pre_boil', to_volume: 'post_boil', loss_l: 4, loss_pct: 13.6 })],
    })
    expect(noLength[0].rate).toBeNull()
    expect(noLength[0].note).toContain('no boil length')
  })

  it('is empty without losses', () => {
    expect(lossRows(null)).toEqual([])
    expect(lossRows(undefined)).toEqual([])
  })
})

describe('efficiencyRows', () => {
  const [mash, brewhouse] = efficiencyRows(LOSSES)

  it('shows a measured efficiency to one decimal', () => {
    expect(mash.value).toBe('78.4 %')
    expect(mash.planned).toBeNull()
  })

  it('names what a missing efficiency needs, and the plan beside it', () => {
    expect(brewhouse.value).toBeNull()
    expect(brewhouse.note).toBe(
      'Needs the measured OG (on the Chilling card, or when you package) and the volume into the fermenter.'
    )
    expect(brewhouse.planned).toBe('planned 75.0 %')
  })

  it('calls an impossible figure what it is', () => {
    const [, impossible] = efficiencyRows({
      ...LOSSES,
      brewhouse_efficiency: { status: 'inconsistent', pct: null, implausible_pct: 112.3, missing: [] },
    })
    expect(impossible.value).toBeNull()
    expect(impossible.note).toContain('112.3 %')
  })
})

describe('the chain of volumes', () => {
  it('lists all five in brew-day order, unrecorded ones as null', () => {
    const chain = volumeChain({ pre_boil_volume_l: 29.5, packaged_volume_l: 21 })
    expect(chain.map((p) => p.key)).toEqual([
      'water_in_volume_l',
      'pre_boil_volume_l',
      'post_boil_volume_l',
      'fermenter_volume_l',
      'packaged_volume_l',
    ])
    expect(chain.map((p) => p.value)).toEqual([null, '29.5 L', null, null, '21 L'])
  })

  it('knows whether anything was recorded', () => {
    expect(hasAnyVolume({})).toBe(false)
    expect(hasAnyVolume({ fermenter_volume_l: 23 })).toBe(true)
  })

  it('joins missing names in plain English', () => {
    expect(describeMissing(['pre_boil_volume_l'])).toBe('the pre-boil volume')
    expect(describeMissing(['measured_og', 'post_boil_volume_l', 'grain_bill'])).toBe(
      'the measured OG (on the Chilling card, or when you package), the post-boil volume and a grain bill with amounts'
    )
  })
})

describe('equipment: measured over N brews', () => {
  it('gives each figure with the number of brews it rests on', () => {
    const rows = equipmentMeasuredRows({
      evaporation_pct_per_h: { mean: 9.63, brews: 3 },
      evaporation_l_per_h: { mean: 5.5, brews: 3 },
      trub_chiller_loss_l: { mean: 2.25, brews: 1 },
      grain_absorption_l_per_kg: { mean: 0.797, brews: 1 },
      fermenter_loss_l: { mean: null, brews: 0 },
      mash_efficiency_pct: { mean: null, brews: 0 },
      brewhouse_efficiency_pct: { mean: 71.04, brews: 2 },
    })
    const byKey = Object.fromEntries(rows.map((r) => [r.key, r]))

    // One evaporation row, in both units.
    expect(byKey.evaporation_pct_per_h).toMatchObject({
      label: 'Evaporation',
      value: '9.6 %/h, 5.5 L/h',
      basis: 'over 3 brews',
    })
    expect(byKey.evaporation_l_per_h).toBeUndefined()
    expect(byKey.trub_chiller_loss_l).toMatchObject({ value: '2.25 L', basis: 'over 1 brew' })
    // The mash loss per kg, which the batch planner uses as grain absorption.
    expect(byKey.grain_absorption_l_per_kg).toMatchObject({
      label: 'Mash loss per kg of grain',
      value: '0.8 L/kg',
      basis: 'over 1 brew',
    })
    expect(byKey.brewhouse_efficiency_pct.value).toBe('71.0 %')
  })

  it('reads a figure no brew recorded as not measured yet, never 0', () => {
    const rows = equipmentMeasuredRows({ fermenter_loss_l: { mean: null, brews: 0 } })
    for (const row of rows) {
      expect(row.value).toBeNull()
      expect(row.basis).toBe('not measured yet')
    }
    expect(hasEquipmentMeasurements(undefined)).toBe(false)
    expect(hasEquipmentMeasurements({ fermenter_loss_l: { mean: null, brews: 0 } })).toBe(false)
    expect(hasEquipmentMeasurements({ fermenter_loss_l: { mean: 1, brews: 1 } })).toBe(true)
  })
})
