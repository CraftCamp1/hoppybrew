/**
 * Where the liquid went, part by part (#457, round 6): the pure rules behind
 * the brew-day prompts, the volumes sheet, the batch page's breakdown and the
 * equipment profile's suggestions. The figures are the backend's worked
 * example (tests/test_modules/test_brew_losses_breakdown.py), so the two
 * sides read the same day.
 */
import { describe, expect, it } from 'vitest'

import {
  buildBrewDayPayload,
  efficiencyRows,
  equipmentMeasuredRows,
  formatClock,
  lossRows,
  measuredSuggestions,
  parseGravityInput,
  recordedTimes,
  whereItWentRows,
  type BrewDayInputs,
  type BrewLosses,
  type WhereItWent,
} from '@/composables/brewVolumes'

// --------------------------------------------------------------------------
// input
// --------------------------------------------------------------------------

describe('parseGravityInput', () => {
  it('reads a point or a comma, to three decimals', () => {
    expect(parseGravityInput('1.046')).toEqual({ state: 'valid', value: 1.046 })
    expect(parseGravityInput('1,0525')).toEqual({ state: 'valid', value: 1.053 })
  })

  it('is empty for an empty box, never 1.000', () => {
    expect(parseGravityInput('')).toEqual({ state: 'empty' })
    expect(parseGravityInput(null)).toEqual({ state: 'empty' })
  })

  it('refuses gravity points and Plato rather than guessing', () => {
    // "46" is 46 points or 46 °P; neither is stored as a gravity.
    expect(parseGravityInput('46').state).toBe('invalid')
    expect(parseGravityInput('12.5').state).toBe('invalid')
    expect(parseGravityInput('abc').state).toBe('invalid')
  })
})

const EMPTY: BrewDayInputs = {
  water_in_volume_l: '',
  pre_boil_volume_l: '',
  post_boil_volume_l: '',
  fermenter_volume_l: '',
  kettle_left_volume_l: '',
  fermenter_left_volume_l: '',
  spilled_volume_l: '',
  pre_boil_gravity: '',
  measured_og: '',
}

describe('buildBrewDayPayload', () => {
  it('sends every box, an empty one as null, and the spill with its step', () => {
    const { payload, errors } = buildBrewDayPayload(
      { ...EMPTY, pre_boil_volume_l: '29,5', spilled_volume_l: '0.5', pre_boil_gravity: '1.046' },
      'boil'
    )

    expect(errors).toEqual({})
    expect(payload).toEqual({
      water_in_volume_l: null,
      pre_boil_volume_l: 29.5,
      post_boil_volume_l: null,
      fermenter_volume_l: null,
      kettle_left_volume_l: null,
      fermenter_left_volume_l: null,
      spilled_volume_l: 0.5,
      spilled_step: 'boil',
      pre_boil_gravity: 1.046,
      measured_og: null,
    })
  })

  it('clears the step with the spill', () => {
    const { payload } = buildBrewDayPayload(EMPTY, 'mash')
    expect(payload?.spilled_step).toBeNull()
  })

  it('sends nothing while a box is wrong, and says which', () => {
    const { payload, errors } = buildBrewDayPayload({ ...EMPTY, measured_og: '52' }, 'mash')
    expect(payload).toBeNull()
    expect(Object.keys(errors)).toEqual(['measured_og'])
  })
})

// --------------------------------------------------------------------------
// the owner's day, as the API returns it
// --------------------------------------------------------------------------

const part = (key: string, label: string, loss_l: number | null, loss_pct: number | null, over = {}) => ({
  key,
  label,
  status: 'recorded' as const,
  loss_l,
  loss_pct,
  excess_l: null,
  ...over,
})

const WENT: WhereItWent = {
  status: 'recorded',
  start: { volume: 'water_in', litres: 36, pct: null },
  end: { volume: 'packaged', litres: 21, pct: 58.3 },
  rows: [
    ['mash.spilled', 'Spilled (lifting the mash basket)', 0.5, 1.4],
    ['mash.rest', 'Grain absorption and mash tun deadspace', 6, 16.7],
    ['boil.rest', 'Evaporation', 4, 11.1],
    ['kettle.kettle_left', 'Left in the kettle (trub and hops)', 1.5, 4.2],
    ['kettle.rest', 'Chiller, hoses and transfer', 1, 2.8],
    ['ferment.fermenter_left', 'Left in the fermenter (yeast and sludge)', 1.4, 3.9],
    ['ferment.rest', 'Hoses and transfer to packaging', 0.6, 1.7],
  ].map(([key, label, litres, pct]) => ({
    key: key as string,
    label: label as string,
    steps: [String(key).split('.')[0]],
    status: 'recorded' as const,
    litres: litres as number,
    pct: pct as number,
    gain_l: null,
    excess_l: null,
    merged_over: [],
  })),
}

const LOSSES: BrewLosses = {
  steps: [
    {
      key: 'kettle',
      label: 'Trub, chiller and hoses',
      from_volume: 'post_boil',
      to_volume: 'fermenter',
      status: 'recorded',
      loss_l: 2.5,
      loss_pct: 9.8,
      gain_l: null,
      missing: [],
      rate_l_per_h: null,
      rate_pct_per_h: null,
      spilled_l: null,
      gear_loss_l: 2.5,
      parts: [
        part('kettle_left', 'Left in the kettle (trub and hops)', 1.5, 5.9),
        part('rest', 'Chiller, hoses and transfer', 1, 3.9),
      ],
    },
  ],
  boil_minutes: 60,
  mash_efficiency: {
    status: 'recorded', pct: 88.4, implausible_pct: null, missing: [], basis: 'pre_boil_gravity',
  },
  brewhouse_efficiency: {
    status: 'recorded', pct: 77.9, implausible_pct: null, missing: [], basis: 'og_fermenter',
  },
  planned_efficiency_pct: 75,
  where_it_went: WENT,
}

describe('lossRows: the parts inside a step', () => {
  it('lists each measured part and the rest in litres, under a plain name for the step', () => {
    const [kettle] = lossRows(LOSSES)
    expect(kettle.what).toBe('Lost between the kettle and the fermenter')
    expect(kettle.parts).toEqual([
      { key: 'kettle_left', label: 'Left in the kettle (trub and hops)', amount: '1.5 L', note: null },
      { key: 'rest', label: 'Chiller, hoses and transfer', amount: '1 L', note: null },
    ])
  })

  it('has no parts list for a step that is one part', () => {
    const one = structuredClone(LOSSES)
    one.steps[0].parts = [part('rest', 'Trub, chiller and hoses', 2.5, 9.8)]
    expect(lossRows(one)[0].parts).toEqual([])
    expect(lossRows(one)[0].what).toBe('Trub, chiller and hoses')
  })

  it('says what is wrong with a rest the parts outgrow, never a negative', () => {
    const odd = structuredClone(LOSSES)
    odd.steps[0].parts = [
      part('kettle_left', 'Left in the kettle (trub and hops)', 3, 11.8),
      part('rest', 'Chiller, hoses and transfer', null, null, { status: 'inconsistent', excess_l: 0.5 }),
    ]
    const rest = lossRows(odd)[0].parts[1]
    expect(rest.amount).toBeNull()
    expect(rest.note).toBe('The parts above add up to 0.5 L more than was lost here. Check them.')
  })
})

describe('whereItWentRows', () => {
  it('gives every loss as a share of the water in, and what reached the keg', () => {
    const went = whereItWentRows(LOSSES)!

    expect(went.start).toBe('36 L of water in')
    expect(went.end).toEqual({ label: 'Packaged', amount: '21 L', pct: 58.3, share: '58.3 %' })
    expect(went.rows.map((r) => [r.label, r.amount, r.share])).toEqual([
      ['Spilled (lifting the mash basket)', '0.5 L', '1.4 %'],
      ['Grain absorption and mash tun deadspace', '6 L', '16.7 %'],
      ['Evaporation', '4 L', '11.1 %'],
      ['Left in the kettle (trub and hops)', '1.5 L', '4.2 %'],
      ['Chiller, hoses and transfer', '1 L', '2.8 %'],
      ['Left in the fermenter (yeast and sludge)', '1.4 L', '3.9 %'],
      ['Hoses and transfer to packaging', '0.6 L', '1.7 %'],
    ])
    expect(went.note).toBeNull()
  })

  it('names the volume a merged row is waiting for', () => {
    const merged = structuredClone(LOSSES)
    merged.where_it_went = {
      status: 'recorded',
      start: { volume: 'pre_boil', litres: 29.5, pct: null },
      end: { volume: 'fermenter', litres: 23, pct: 78 },
      rows: [{
        key: 'boil+kettle.rest',
        label: 'Evaporation + trub, chiller and hoses',
        steps: ['boil', 'kettle'],
        status: 'recorded',
        litres: 6.5,
        pct: 22,
        gain_l: null,
        excess_l: null,
        merged_over: ['post_boil_volume_l'],
      }],
    }

    const went = whereItWentRows(merged)!
    expect(went.start).toBe('29.5 L in the kettle before the boil')
    expect(went.end?.label).toBe('Into the fermenter')
    expect(went.rows[0].note).toBe('Together, because the post-boil volume was not recorded.')
  })

  it('flags a span that gained volume and says the rows do not add up', () => {
    const odd = structuredClone(LOSSES)
    odd.where_it_went!.status = 'inconsistent'
    odd.where_it_went!.rows[2] = {
      ...odd.where_it_went!.rows[2], status: 'inconsistent', litres: null, pct: null, gain_l: 1,
    }
    const went = whereItWentRows(odd)!
    expect(went.rows[2].amount).toBeNull()
    expect(went.rows[2].note).toMatch(/1 L more came out than went in/)
    expect(went.note).toMatch(/do not add up/)
  })

  it('is null with fewer than two volumes', () => {
    const none = structuredClone(LOSSES)
    none.where_it_went = { status: 'not_recorded', start: null, end: null, rows: [] }
    expect(whereItWentRows(none)).toBeNull()
    expect(whereItWentRows(null)).toBeNull()
  })
})

describe('efficiencyRows: which measurement it came from', () => {
  it('says the mash figure was measured before the boil', () => {
    const [mash, brewhouse] = efficiencyRows(LOSSES)
    expect(mash.basis).toBe('From the pre-boil gravity and volume')
    expect(brewhouse.basis).toBe('From the OG and the volume into the fermenter')
  })
})

// --------------------------------------------------------------------------
// times
// --------------------------------------------------------------------------

describe('recordedTimes', () => {
  it('gives the clock time each brew-day volume was saved, and the packaging day', () => {
    const times = recordedTimes(
      {
        brew_day_state: {
          volumesRecordedAt: {
            pre_boil_volume_l: '2026-12-06T10:05:00Z',
            post_boil_volume_l: '2026-12-06T11:20:00Z',
            fermenter_volume_l: 'not a time',
          },
        },
        pre_boil_volume_l: 29.5,
        post_boil_volume_l: 25.5,
        fermenter_volume_l: 23,
        packaged_volume_l: 21,
        packaging_date: '2027-01-10',
      },
      'Europe/Berlin'
    )
    expect(times).toEqual({
      pre_boil_volume_l: 'at 11:05',
      post_boil_volume_l: 'at 12:20',
      packaged_volume_l: 'on 10 Jan',
    })
  })

  it('shows no time for a volume that is no longer recorded', () => {
    const times = recordedTimes({
      brew_day_state: { volumesRecordedAt: { pre_boil_volume_l: '2026-12-06T10:05:00Z' } },
      pre_boil_volume_l: null,
    })
    expect(times).toEqual({})
  })

  it('formats a clock time in 24 hours', () => {
    expect(formatClock('2026-12-06T21:07:00Z', 'UTC')).toBe('21:07')
    expect(formatClock(null)).toBeNull()
  })
})

// --------------------------------------------------------------------------
// equipment: a suggestion, never an overwrite
// --------------------------------------------------------------------------

describe('measuredSuggestions', () => {
  const profile = {
    evap_rate: 0,
    trub_chiller_loss: 2,
    brewhouse_efficiency: 75,
    mash_efficiency: null,
    measured_from_brews: {
      evaporation_pct_per_h: { mean: 10.6, brews: 4 },
      evaporation_l_per_h: { mean: 3.1, brews: 4 },
      trub_chiller_loss_l: { mean: 2.0, brews: 3 },
      brewhouse_efficiency_pct: { mean: 72.4, brews: 2 },
      mash_efficiency_pct: { mean: null, brews: 0 },
    },
  }

  it('offers each measured figure that differs from the typed one', () => {
    expect(measuredSuggestions(profile)).toEqual([
      {
        field: 'evap_rate',
        label: 'Evaporation',
        value: 10.6,
        measured: '10.6 %/h (3.1 L/h)',
        current: '0.0 %/h',
        basis: 'over 4 brews',
      },
      {
        field: 'brewhouse_efficiency',
        label: 'Brewhouse efficiency',
        value: 72.4,
        measured: '72.4 %',
        current: '75.0 %',
        basis: 'over 2 brews',
      },
    ])
  })

  it('offers nothing that was not measured or already matches', () => {
    expect(measuredSuggestions({ ...profile, measured_from_brews: {} })).toEqual([])
    expect(measuredSuggestions(null)).toEqual([])
  })

  it('reads an unset typed value as not set, not 0', () => {
    const unset = { ...profile, evap_rate: null }
    expect(measuredSuggestions(unset)[0].current).toBe('not set')
  })
})

describe('equipmentMeasuredRows: the leftovers', () => {
  it('lists what stayed behind in the kettle and the fermenter', () => {
    const rows = equipmentMeasuredRows({
      kettle_left_l: { mean: 1.25, brews: 2 },
      fermenter_left_l: { mean: null, brews: 0 },
    })
    const byKey = Object.fromEntries(rows.map((r) => [r.key, r]))
    expect(byKey.kettle_left_l).toMatchObject({ value: '1.25 L', basis: 'over 2 brews' })
    expect(byKey.fermenter_left_l).toMatchObject({ value: null, basis: 'not measured yet' })
  })
})
