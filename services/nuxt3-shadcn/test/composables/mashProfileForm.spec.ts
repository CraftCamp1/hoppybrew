/**
 * What the new-mash-profile form sends (#626): an empty number box is null,
 * not the "" that the API refuses, and its display text goes with it.
 */
import { describe, expect, it } from 'vitest'

import { mashProfileWriteBody, mashStepWriteBody, type MashProfileForm } from '@/composables/mashProfileForm'

const FORM: MashProfileForm = {
  name: 'Single infusion',
  version: 1,
  grain_temp: 20,
  tun_temp: 20,
  sparge_temp: 76,
  ph: 5.4,
  tun_weight: 15,
  tun_specific_heat: 3,
  notes: '',
  display_grain_temp: '20 °C',
  display_tun_temp: '20 °C',
  display_sparge_temp: '76 °C',
  display_tun_weight: '15 lb',
}

describe('mashProfileWriteBody', () => {
  it('sends the numbers and writes the display fields from them', () => {
    expect(mashProfileWriteBody({ ...FORM, grain_temp: 18, display_grain_temp: 'stale' })).toEqual({
      ...FORM, grain_temp: 18, display_grain_temp: '18 °C',
    })
  })

  it('sends a cleared box as null, with no display text for it', () => {
    // What `v-model.number` leaves in a box that was cleared.
    const cleared = { ...FORM, sparge_temp: '', ph: '', tun_weight: '' } as unknown as MashProfileForm
    const body = mashProfileWriteBody(cleared)
    expect(body).toMatchObject({
      sparge_temp: null, ph: null, tun_weight: null,
      display_sparge_temp: null, display_tun_weight: null,
      grain_temp: 20, display_grain_temp: '20 °C', notes: '',
    })
  })

  it('keeps 0, which is a value', () => {
    expect(mashProfileWriteBody({ ...FORM, tun_weight: 0 })).toMatchObject({ tun_weight: 0, display_tun_weight: '0 lb' })
  })
})

describe('mashStepWriteBody', () => {
  it('sends a step with version 1 and its temperature as display text', () => {
    expect(mashStepWriteBody({ name: 'Rest', step_temp: 66, step_time: 60, ramp_time: 2 })).toEqual({
      name: 'Rest', step_temp: 66, step_time: 60, ramp_time: 2, version: 1, display_step_temp: '66 °C',
    })
  })

  it('sends cleared boxes as null, with no " °C" for an empty temperature', () => {
    // The step designer lets a cleared box through as "".
    expect(mashStepWriteBody({ name: 'Rest', step_temp: '', step_time: '', ramp_time: 0 })).toEqual({
      name: 'Rest', step_temp: null, step_time: null, ramp_time: 0, version: 1, display_step_temp: null,
    })
  })
})
