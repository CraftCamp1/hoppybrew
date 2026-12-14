/**
 * The brew day's pure helpers (#66), split out of BrewDayWorkflow.vue: the
 * saved state over the defaults, the phase a reload opens on, the timers'
 * arithmetic, the boil additions and timeline, the mash pH readout and the
 * learned heat profile (brewDay.ts and brewDayMash.ts).
 */
import { describe, expect, it } from 'vitest'

import {
  BREW_DAY_INIT_TASKS,
  SPARGE_HEAT_DEFAULT_MIN,
  boilAdditionLeftPct,
  brewDayBoilAdditions,
  brewDayCurrentPhase,
  brewDayElapsedMinutes,
  brewDayElapsedSeconds,
  brewDayWhirlpoolHops,
  defaultBrewDayState,
  formatBrewDayElapsed,
  groupBoilAdditions,
  isWhirlpoolHop,
  parseBrewDayNumber,
  restoreBrewDayState,
} from '@/composables/brewDay'
import {
  foldLearnedRamps,
  hasAnyMashActual,
  learnedRampFor,
  mashPhReadout,
  mashPhRequestBody,
  mashStepKey,
  plannedMashEndMinutes,
  spargeHeatAtMinutes,
  toMashActualChartSteps,
  toMashChartSteps,
} from '@/composables/brewDayMash'

const T0 = Date.parse('2026-12-10T08:00:00Z')

describe('restoreBrewDayState', () => {
  it('starts on the defaults', () => {
    const s = restoreBrewDayState(null)
    expect(s).toEqual(defaultBrewDayState())
    expect(s.spargeHeatMinutes).toBe(SPARGE_HEAT_DEFAULT_MIN)
    expect(Object.keys(s.init)).toEqual(BREW_DAY_INIT_TASKS.map((t) => t.key))
    expect(s.cleaning).toEqual({ kettle: false, chiller: false, grain: false, tomorrow: false })
  })

  it('lays the saved state over the defaults, key by key', () => {
    const s = restoreBrewDayState({
      init: { heatWater: true },
      mashStartedAt: '2026-12-10T08:00:00Z',
      whirlpoolMinutes: null,
      alarmsFired: { 'mash:complete': true },
    })
    expect(s.init).toEqual({ heatWater: true, grindGrains: false, layoutIngredients: false, programMash: false })
    expect(s.mashStartedAt).toBe('2026-12-10T08:00:00Z')
    // `??`: a saved null falls back to the default, as it always did.
    expect(s.whirlpoolMinutes).toBe(20)
    expect(s.alarmsFired).toEqual({ 'mash:complete': true })
    expect(s.chillTransferred).toBe(false)
  })
})

describe('brewDayCurrentPhase', () => {
  const at = (patch: Record<string, unknown>) => brewDayCurrentPhase(restoreBrewDayState(patch))

  it('opens on the phase the brew is in', () => {
    expect(at({})).toBe('init')
    expect(at({ init: Object.fromEntries(BREW_DAY_INIT_TASKS.map((t) => [t.key, true])) })).toBe('mashing')
    expect(at({ mashStartedAt: 'x' })).toBe('mashing')
    expect(at({ mashStartedAt: 'x', boilStartedAt: 'y' })).toBe('boil')
    expect(at({ boilStartedAt: 'y', chillTemp: 30 })).toBe('chilling')
    expect(at({ whirlpoolStartedAt: 'z' })).toBe('chilling')
    expect(at({ chillPitched: true })).toBe('cleaning')
  })
})

describe('the timers', () => {
  it('formats hh:mm:ss and never runs backwards', () => {
    expect(formatBrewDayElapsed(null, T0)).toBeNull()
    expect(formatBrewDayElapsed('2026-12-10T08:00:00Z', T0 + 3_725_900)).toBe('01:02:05')
    expect(formatBrewDayElapsed('2026-12-10T08:00:00Z', T0 - 5000)).toBe('00:00:00')
    expect(brewDayElapsedSeconds('2026-12-10T08:00:00Z', T0 + 61_999)).toBe(61)
  })

  it('counts minutes to one decimal', () => {
    expect(brewDayElapsedMinutes(null, T0)).toBeNull()
    expect(brewDayElapsedMinutes('2026-12-10T08:00:00Z', T0 + 90_000)).toBe(1.5)
    expect(brewDayElapsedMinutes('2026-12-10T08:00:00Z', T0 + 64_000)).toBe(1.1)
  })
})

describe('parseBrewDayNumber', () => {
  it('reads a number, and an empty or unparsable box as "not set"', () => {
    expect(parseBrewDayNumber('5.4')).toBe(5.4)
    expect(parseBrewDayNumber('5.')).toBe(5)
    expect(parseBrewDayNumber('0')).toBe(0)
    expect(parseBrewDayNumber('')).toBeNull()
    expect(parseBrewDayNumber('  ')).toBeNull()
    expect(parseBrewDayNumber('abc')).toBeNull()
  })
})

describe('boil additions', () => {
  const hops = [
    { id: 1, name: 'Magnum', amount: 20, use: 'Boil', time: 60 },
    { id: 2, name: 'Cascade', amount: 30, use: 'Boil', time: 10 },
    { id: 3, name: 'Citra', amount: 40, use: 'Whirlpool', time: 20 },
    { id: 4, name: 'Mosaic', amount: 50, use: 'Dry Hop', time: 4 },
    { id: 5, name: 'No time', amount: 5, use: 'Boil', time: null },
    { id: 6, name: 'Amarillo', amount: 10, use: 'Hop stand', time: 0 },
  ]
  const miscs = [
    { id: 1, name: 'Irish Moss', amount: 5, unit: 'g', use: 'Boil', time: 10 },
    { id: 2, name: 'Gypsum', amount: 4, use: 'Mash', time: 60 },
  ]

  it('lists boil hops and boil miscs, longest first, without dry or whirlpool hops', () => {
    expect(brewDayBoilAdditions(hops, miscs)).toEqual([
      { key: 'hop-1', name: 'Magnum', amount: '20 g', time: 60 },
      { key: 'hop-2', name: 'Cascade', amount: '30 g', time: 10 },
      { key: 'misc-1', name: 'Irish Moss', amount: '5g', time: 10 },
    ])
  })

  it('groups same-time additions for the timeline', () => {
    const groups = groupBoilAdditions(brewDayBoilAdditions(hops, miscs))
    expect(groups.map((g) => [g.time, g.items.map((i) => i.key)])).toEqual([
      [60, ['hop-1']],
      [10, ['hop-2', 'misc-1']],
    ])
  })

  it('lists the whirlpool, aroma and hopstand hops for the whirlpool', () => {
    expect(isWhirlpoolHop('Aroma')).toBe(true)
    expect(isWhirlpoolHop('Boil')).toBe(false)
    expect(brewDayWhirlpoolHops(hops).map((h) => h.key)).toEqual(['whp-3', 'whp-6'])
  })

  it('places an addition at boilTime − time along the boil', () => {
    expect(boilAdditionLeftPct(60, 60)).toBe(0)
    expect(boilAdditionLeftPct(15, 60)).toBe(75)
    expect(boilAdditionLeftPct(90, 60)).toBe(0)
    expect(boilAdditionLeftPct(10, 0)).toBe(0)
  })
})

describe('mashPhReadout', () => {
  it('is null until a pH is measured', () => {
    expect(mashPhReadout(null, 5.4)).toBeNull()
  })

  it('is in range inside 5.2-5.6, with the gap to the prediction', () => {
    expect(mashPhReadout(5.4, 5.33)).toEqual({ measured: 5.4, inRange: true, offset: 0.07, tone: 'ok', dose: null })
  })

  it('doses lactic acid above the window and baking soda below it', () => {
    const high = mashPhReadout(5.72, null)!
    expect(high.tone).toBe('high')
    expect(high.offset).toBeNull()
    expect(high.dose).toContain('roughly 3.2 mL of 88% lactic acid')
    const low = mashPhReadout(5.0, null)!
    expect(low.tone).toBe('low')
    expect(low.dose).toContain('roughly 4 g of baking soda')
  })
})

describe('mashPhRequestBody', () => {
  const water = { calcium: 110, magnesium: -2, sodium: 15, chloride: 60, sulfate: 200, bicarbonate: '40' }

  it('asks nothing without water or without grain', () => {
    expect(mashPhRequestBody(null, [{ amount: 5 }], 'srm')).toBeNull()
    expect(mashPhRequestBody(water, [{ amount: 0 }], 'srm')).toBeNull()
  })

  it('sends the ions (never negative) and the weighed grist', () => {
    expect(
      mashPhRequestBody(water, [{ name: 'Pils', amount: 4.5, color: 3.5, type: 'Grain' }, { name: 'none', amount: 0 }], 'srm')
    ).toEqual({
      water_profile: { calcium: 110, magnesium: 0, sodium: 15, chloride: 60, sulfate: 200, bicarbonate: 40 },
      grist: [{ name: 'Pils', weight_kg: 4.5, color: 3.5, type: 'Grain' }],
      color_unit: 'srm',
      target_ph: 5.4,
    })
  })
})

describe('the mash profile and the learned ramps', () => {
  const steps = [
    { id: 1, name: 'Protein rest', step_temp: 52, step_time: 10, ramp_time: 5 },
    { id: 2, name: 'Saccharification', step_temp: 66, step_time: 60, ramp_time: 10 },
    { id: 3, name: '', step_temp: 100, step_time: 0, ramp_time: 15 },
  ]
  const learned = { '66': { avgMin: 12.5, n: 2 } }

  it('keys a step by id, or by position without one', () => {
    expect(mashStepKey({ id: 7 }, 0)).toBe('7')
    expect(mashStepKey({}, 2)).toBe('idx-2')
  })

  it('prefers the learned ramp in the planned curve', () => {
    expect(learnedRampFor(learned, '66')).toBe(12.5)
    expect(learnedRampFor(learned, 52)).toBeNull()
    expect(toMashChartSteps(steps, learned)).toEqual([
      { name: 'Protein rest', temperature: 52, hold: 10, ramp: 5 },
      { name: 'Saccharification', temperature: 66, hold: 60, ramp: 12.5 },
      { name: 'Step', temperature: 100, hold: 0, ramp: 15 },
    ])
  })

  it('ends the planned mash before the ramp-to-boil step', () => {
    expect(plannedMashEndMinutes(toMashChartSteps(steps, learned))).toBe(87.5)
  })

  it('puts the sparge alarm its lead time before the planned end', () => {
    expect(spargeHeatAtMinutes(45, 87.5)).toBe(42.5)
    expect(spargeHeatAtMinutes(120, 87.5)).toBe(0)
    expect(spargeHeatAtMinutes(null, 87.5)).toBeNull()
    expect(spargeHeatAtMinutes(0, 87.5)).toBeNull()
    expect(spargeHeatAtMinutes(30, 0)).toBeNull()
  })

  it('draws the as-brewed curve only once an actual is recorded', () => {
    expect(hasAnyMashActual(steps, {})).toBe(false)
    expect(toMashActualChartSteps(steps, {})).toBeNull()
    const actuals = { '2': { ramp: 14, temp: 65.5 } }
    expect(hasAnyMashActual(steps, actuals)).toBe(true)
    expect(toMashActualChartSteps(steps, actuals)![1]).toEqual({
      name: 'Saccharification',
      temperature: 65.5,
      hold: 60,
      ramp: 14,
    })
  })

  it('folds the recorded ramps into the running average per temperature', () => {
    const ramps = foldLearnedRamps(learned, steps, {
      '1': { ramp: 6, temp: null },
      '2': { ramp: 14, temp: 66 },
      '3': { ramp: null, temp: 99 },
    })
    expect(ramps).toEqual({ '52': { avgMin: 6, n: 1 }, '66': { avgMin: 13, n: 3 } })
    // The learned profile it started from is not changed.
    expect(learned).toEqual({ '66': { avgMin: 12.5, n: 2 } })
  })
})
