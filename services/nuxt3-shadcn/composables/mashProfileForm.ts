/**
 * What the new-mash-profile form (pages/profiles/mash/newMash.vue) sends.
 *
 * An empty number box is sent as null, "not set", rather than the "" that
 * `v-model.number` leaves in a cleared box and the API refuses (#626). The
 * display fields follow the numbers: a cleared grain temperature is no
 * display text, not "null °C" or " °C".
 */
import { blankNumbersToNull } from '@/lib/blankNumbers'

export interface MashProfileForm {
  name: string
  version: number
  grain_temp: number | null
  tun_temp: number | null
  sparge_temp: number | null
  ph: number | null
  tun_weight: number | null
  tun_specific_heat: number | null
  notes: string
  display_grain_temp: string | null
  display_tun_temp: string | null
  display_sparge_temp: string | null
  display_tun_weight: string | null
}

export const MASH_NUMBER_KEYS = [
  'grain_temp',
  'tun_temp',
  'sparge_temp',
  'ph',
  'tun_weight',
  'tun_specific_heat',
] as const satisfies readonly (keyof MashProfileForm)[]

/** `value` with its unit, or null when there is no value. */
const withUnit = (value: number | null, unit: string) =>
  value === null || value === undefined ? null : `${value} ${unit}`

/** The request body for `form`: empty numbers null, display fields to match. */
export const mashProfileWriteBody = (form: MashProfileForm): MashProfileForm => {
  const body = blankNumbersToNull(form, MASH_NUMBER_KEYS)
  return {
    ...body,
    display_grain_temp: withUnit(body.grain_temp, '°C'),
    display_tun_temp: withUnit(body.tun_temp, '°C'),
    display_sparge_temp: withUnit(body.sparge_temp, '°C'),
    display_tun_weight: withUnit(body.tun_weight, 'lb'),
  }
}

/** A mash step's number boxes, in the step designer. */
export const MASH_STEP_NUMBER_KEYS = ['step_temp', 'step_time', 'ramp_time'] as const

type MashStepNumbers = Partial<
  Record<(typeof MASH_STEP_NUMBER_KEYS)[number], unknown>
>

/**
 * The request body for one step of a new profile: the step with its empty
 * number boxes null (#626), version 1, and the temperature's display text --
 * none for an empty temperature, where it used to read " °C".
 */
export const mashStepWriteBody = <T extends MashStepNumbers>(step: T) => {
  const body = blankNumbersToNull(step, MASH_STEP_NUMBER_KEYS)
  const temp = body.step_temp
  return {
    ...body,
    version: 1,
    display_step_temp:
      temp === null || temp === undefined ? null : `${String(temp)} °C`,
  }
}
