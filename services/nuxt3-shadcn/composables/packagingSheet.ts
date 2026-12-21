/**
 * The packaging sheet's rules, as pure functions (#66: split out of
 * `components/batch/BatchPackagingSheet.vue`; the sheet's own header says why
 * it pre-fills and why it does not pre-validate).
 *
 * The form comes in two halves. `PackagingForm` holds the values that are
 * already the right type (dates and the closed sets). `PackagingRaw` holds the
 * number boxes as `v-model` leaves them (#587): Vue casts the value of a
 * `type="number"` input, so a box holds a number once something is typed and
 * "" while it is empty. That "" is what keeps "he cleared it" (send null)
 * apart from 0; `packagingNumber` turns a box into the number or null to
 * send, in one place.
 *
 * Names carry a `packaging` prefix because Nuxt auto-imports every top-level
 * composable export app-wide (`addDays` is already taken).
 */
import type { BatchPackagePayload } from '@/composables/useBatches'

export type PackagingCarbonationMethod = '' | 'priming' | 'forced' | 'none'
export type PackagingPackageType = '' | 'keg' | 'bottles' | 'both'
export type PackagingSugarType = 'table' | 'corn' | 'dme' | 'honey'

export interface PackagingForm {
  packaging_date: string
  package_type: PackagingPackageType
  carbonation_method: PackagingCarbonationMethod
  priming_sugar_type: PackagingSugarType
  ready_to_drink_date: string
  notes: string
}

/** A number box's value: a number, or "" while the box is empty. */
export type PackagingNumberInput = number | ''

export interface PackagingRaw {
  packaged_volume_l: PackagingNumberInput
  measured_og: PackagingNumberInput
  measured_fg: PackagingNumberInput
  measured_abv: PackagingNumberInput
  target_co2_volumes: PackagingNumberInput
  priming_sugar_g: PackagingNumberInput
  priming_temp_c: PackagingNumberInput
  carb_pressure_psi: PackagingNumberInput
  carb_temp_c: PackagingNumberInput
}

/**
 * The batch as the sheet reads it: its id and the packaging columns already
 * recorded, any of which may be null (or a date-time string for the dates).
 */
export type PackagingBatch =
  | ({ id?: unknown; conditioning_temp_c?: unknown } & Partial<
      Record<keyof PackagingForm | keyof PackagingRaw, unknown>
    >)
  | null
  | undefined

/** What the conditioning page's prompt says the beer went into. */
export type PackagingPreset = 'keg' | 'bottles'

/**
 * Fill in what the prompt already said (2.3.0): "Kegs" or "Bottles", and the
 * carbonation that goes with it, where the record has none of its own. A
 * recorded value always wins.
 */
export function packagingApplyPreset(
  form: Pick<PackagingForm, 'package_type' | 'carbonation_method'>,
  preset: PackagingPreset | null | undefined
): void {
  if (!preset) return
  if (!form.package_type) form.package_type = preset
  if (!form.carbonation_method) {
    form.carbonation_method = preset === 'keg' ? 'forced' : 'priming'
  }
}

export const PACKAGING_CARBONATION_CHOICES: {
  value: Exclude<PackagingCarbonationMethod, ''>
  label: string
}[] = [
  { value: 'priming', label: 'Priming sugar' },
  { value: 'forced', label: 'Forced CO2' },
  { value: 'none', label: 'Not carbonated' },
]

/** The sheet before any batch is loaded into it. */
export function emptyPackagingForm(): PackagingForm {
  return {
    packaging_date: '',
    package_type: '',
    carbonation_method: '',
    priming_sugar_type: 'table',
    ready_to_drink_date: '',
    notes: '',
  }
}

export function emptyPackagingRaw(): PackagingRaw {
  return {
    packaged_volume_l: '',
    measured_og: '',
    measured_fg: '',
    measured_abv: '',
    target_co2_volumes: '',
    priming_sugar_g: '',
    priming_temp_c: '',
    carb_pressure_psi: '',
    carb_temp_c: '',
  }
}

/**
 * A number box's value, or null when it is empty or not a number yet.
 *
 * Takes text as well as a number: Vue leaves the raw text in place when it
 * cannot parse it, and a stored column may arrive as text.
 */
export function packagingNumber(
  value: PackagingNumberInput | string | null | undefined
): number | null {
  if (value === null || value === undefined || String(value).trim() === '') {
    return null
  }
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * A stored number as a number box's value: "" for a column that is null, or
 * that holds something that is not a number, so it shows as an empty box.
 */
export function packagingInputValue(value: unknown): PackagingNumberInput {
  if (typeof value !== 'number' && typeof value !== 'string') return ''
  return packagingNumber(value) ?? ''
}

/** A date column as the `type="date"` input wants it. */
export function packagingDateValue(value: unknown): string {
  return value ? String(value).slice(0, 10) : ''
}

/** Today as `YYYY-MM-DD`, in the browser's own time zone. */
export function packagingToday(): string {
  const d = new Date()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

/** `dateStr` plus `days`, as `YYYY-MM-DD`; "" for a date that does not parse. */
export function packagingAddDays(dateStr: string, days: number): string {
  const d = new Date(`${dateStr}T00:00:00`)
  if (Number.isNaN(d.getTime())) return ''
  d.setDate(d.getDate() + days)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

/**
 * The sheet pre-filled from the batch. The endpoint assigns all fourteen
 * packaging columns from the request, so every field starts at what is
 * already recorded, and only the packaging date falls back to today. The
 * note always starts empty: it is a new note on this packaging run.
 */
export function packagingFormFromBatch(
  batch: PackagingBatch,
  today: string
): { form: PackagingForm; raw: PackagingRaw } {
  const b = batch ?? {}
  return {
    form: {
      packaging_date: packagingDateValue(b.packaging_date) || today,
      package_type: (b.package_type ?? '') as PackagingPackageType,
      carbonation_method: (b.carbonation_method ?? '') as PackagingCarbonationMethod,
      priming_sugar_type: (b.priming_sugar_type ?? 'table') as PackagingSugarType,
      ready_to_drink_date: packagingDateValue(b.ready_to_drink_date),
      notes: '',
    },
    raw: {
      packaged_volume_l: packagingInputValue(b.packaged_volume_l),
      measured_og: packagingInputValue(b.measured_og),
      measured_fg: packagingInputValue(b.measured_fg),
      measured_abv: packagingInputValue(b.measured_abv),
      target_co2_volumes: packagingInputValue(b.target_co2_volumes),
      priming_sugar_g: packagingInputValue(b.priming_sugar_g),
      priming_temp_c: packagingInputValue(b.priming_temp_c),
      carb_pressure_psi: packagingInputValue(b.carb_pressure_psi),
      // One temperature for a kegged beer (2.3.0): the keg is held at the
      // conditioning temperature, so that is the starting point when the
      // record has no keg temperature of its own.
      carb_temp_c: packagingInputValue(b.carb_temp_c ?? b.conditioning_temp_c),
    },
  }
}

/** The suggested ready-to-drink date for the method, or "" when there is none. */
export function packagingSuggestedReadyDate(
  readyDays: Record<string, number | null>,
  form: Pick<PackagingForm, 'carbonation_method' | 'packaging_date'>
): string {
  const days = readyDays[form.carbonation_method]
  if (days == null || !form.packaging_date) return ''
  return packagingAddDays(form.packaging_date, days)
}

/** The line under the ready-to-drink date. */
export function packagingReadyHint(
  readyDays: Record<string, number | null>,
  method: PackagingCarbonationMethod,
  touched: boolean
): string {
  const days = readyDays[method]
  if (touched || days == null) {
    return 'Leave this empty if you do not know yet -- the calendar only shows a date you have actually recorded.'
  }
  return `Suggested: ${days} days after packaging, which is how long ${
    method === 'priming'
      ? 'bottles usually need warm'
      : 'a keg usually needs at pressure'
  }. Change it to whatever you expect.`
}

/** What the backend needs for the chosen branch's live CO2 figure, or null. */
export function packagingCo2Request(
  form: Pick<PackagingForm, 'carbonation_method' | 'priming_sugar_type'>,
  raw: PackagingRaw
): { path: string; body: Record<string, unknown> } | null {
  const volume = packagingNumber(raw.packaged_volume_l)
  const sugar = packagingNumber(raw.priming_sugar_g)
  const primingTemp = packagingNumber(raw.priming_temp_c)
  const psi = packagingNumber(raw.carb_pressure_psi)
  const kegTemp = packagingNumber(raw.carb_temp_c)

  if (form.carbonation_method === 'priming') {
    if (volume === null || volume <= 0 || sugar === null || primingTemp === null) {
      return null
    }
    return {
      path: '/api/calculators/co2-volumes-from-priming',
      body: {
        volume_l: volume,
        sugar_g: sugar,
        temp_c: primingTemp,
        sugar_type: form.priming_sugar_type,
      },
    }
  }
  if (form.carbonation_method === 'forced') {
    if (psi === null || kegTemp === null) return null
    return {
      path: '/api/calculators/co2-volumes-from-pressure',
      body: { psi, temp_c: kegTemp },
    }
  }
  return null
}

/** The body of `POST /batches/{id}/package`. */
export function packagingPayload(form: PackagingForm, raw: PackagingRaw): BatchPackagePayload {
  const method = form.carbonation_method === '' ? null : form.carbonation_method
  return {
    packaging_date: form.packaging_date || null,
    package_type: form.package_type === '' ? null : form.package_type,
    packaged_volume_l: packagingNumber(raw.packaged_volume_l),
    measured_og: packagingNumber(raw.measured_og),
    measured_fg: packagingNumber(raw.measured_fg),
    measured_abv: packagingNumber(raw.measured_abv),
    carbonation_method: method,
    // A target only means something for a beer that was carbonated
    // (a review point). The input is hidden for "Not carbonated", so
    // sending it anyway stored a target volume -- usually a leftover from a
    // branch the brewer had tried and moved away from -- against a still beer,
    // and the packaged card would then show a carbonation it never had.
    target_co2_volumes:
      method === 'priming' || method === 'forced'
        ? packagingNumber(raw.target_co2_volumes)
        : null,
    // Only the chosen branch's fields are sent. Sending the other branch's
    // leftovers would store, say, a keg pressure against a bottled batch and
    // the packaged card would then show a carbonation the beer never had.
    priming_sugar_type: method === 'priming' ? form.priming_sugar_type : null,
    priming_sugar_g: method === 'priming' ? packagingNumber(raw.priming_sugar_g) : null,
    priming_temp_c: method === 'priming' ? packagingNumber(raw.priming_temp_c) : null,
    carb_pressure_psi: method === 'forced' ? packagingNumber(raw.carb_pressure_psi) : null,
    carb_temp_c: method === 'forced' ? packagingNumber(raw.carb_temp_c) : null,
    ready_to_drink_date: form.ready_to_drink_date || null,
    notes: form.notes.trim() || null,
  }
}
