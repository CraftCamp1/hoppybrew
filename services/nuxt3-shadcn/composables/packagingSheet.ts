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
import { plural } from '@/lib/plural'
import type { BatchKegPayload, BatchPackagePayload } from '@/composables/useBatches'
import { tx } from '@/lib/translate'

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
  | ({ id?: unknown; conditioning_temp_c?: unknown; kegs?: unknown } & Partial<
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
  { value: 'priming', label: tx('Priming sugar') },
  { value: 'forced', label: tx('Forced CO2') },
  { value: 'none', label: tx('Not carbonated') },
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

// ---------------------------------------------------------------------------
// The kegs, one by one
// ---------------------------------------------------------------------------

/** A keg in the sheet: its boxes as `v-model` leaves them. */
export interface PackagingKegRow {
  label: string
  size_l: PackagingNumberInput
  volume_l: PackagingNumberInput
}

/** The size the first keg added starts at: a corny keg. */
export const PACKAGING_KEG_SIZE_L = 19

/** The quick answers to "how full?", as a share of the keg's size. */
export const PACKAGING_KEG_FILLS: { label: string; title: string; share: number }[] = [
  { label: tx('Full'), title: tx('Full'), share: 1 },
  { label: '¾', title: tx('Three quarters full'), share: 0.75 },
  { label: '½', title: tx('Half full'), share: 0.5 },
]

const litres = (value: number) => Math.round(value * 100) / 100

/** What a keg of `size` holds at a quick fill, or "" without a size. */
export function packagingKegFill(
  size: PackagingNumberInput | string,
  share: number
): PackagingNumberInput {
  const n = packagingNumber(size)
  return n === null || n <= 0 ? '' : litres(n * share)
}

/**
 * The next keg: as big as the last one listed (19 L for the first) and full.
 * Kegs of one batch are usually alike, so adding three is three taps.
 */
export function packagingNewKeg(rows: PackagingKegRow[]): PackagingKegRow {
  const last = rows.length ? packagingNumber(rows[rows.length - 1]!.size_l) : null
  const size = last !== null && last > 0 ? last : PACKAGING_KEG_SIZE_L
  return { label: '', size_l: size, volume_l: size }
}

/** Whether a keg holds exactly a quick fill of its size ("is it full?"). */
export function packagingKegIsFilled(row: PackagingKegRow, share: number): boolean {
  const volume = packagingNumber(row.volume_l)
  return volume !== null && volume === packagingKegFill(row.size_l, share)
}

/**
 * A new size for a keg. A keg that was at a quick fill stays at it ("full"
 * stays full when 19 L becomes 9.5 L); litres typed by hand are left alone.
 */
export function packagingKegResize(row: PackagingKegRow, size: PackagingNumberInput): void {
  const kept = PACKAGING_KEG_FILLS.find((fill) => packagingKegIsFilled(row, fill.share))
  row.size_l = size
  if (kept) row.volume_l = packagingKegFill(size, kept.share)
}

/** The batch's kegs as the sheet's rows; none for a record that is one total. */
export function packagingKegsFromBatch(batch: PackagingBatch): PackagingKegRow[] {
  const kegs = batch?.kegs
  if (!Array.isArray(kegs)) return []
  return kegs.map((keg) => ({
    label: typeof keg?.label === 'string' ? keg.label : '',
    size_l: packagingInputValue(keg?.size_l),
    volume_l: packagingInputValue(keg?.volume_l),
  }))
}

/** Whether what the beer went into has kegs to list. */
export const packagingHasKegs = (type: PackagingPackageType) =>
  type === 'keg' || type === 'both'

/** What the kegs listed hold together; null when none has a volume yet. */
export function packagingKegsTotal(rows: PackagingKegRow[]): number | null {
  const volumes = rows
    .map((row) => packagingNumber(row.volume_l))
    .filter((v): v is number => v !== null)
  return volumes.length ? litres(volumes.reduce((a, b) => a + b, 0)) : null
}

/** A keg with more in it than it holds: the server would refuse it. */
export function packagingKegOverfull(row: PackagingKegRow): boolean {
  const size = packagingNumber(row.size_l)
  const volume = packagingNumber(row.volume_l)
  return size !== null && volume !== null && volume > size
}

/**
 * Whether the packaged volume is the kegs' sum and not typed: a kegged
 * batch that lists its kegs. With bottles as well ("both") the total is
 * more than the kegs and stays typed.
 */
export function packagingTotalFromKegs(
  type: PackagingPackageType,
  rows: PackagingKegRow[]
): boolean {
  return type === 'keg' && rows.length > 0
}

/** "3 kegs, 47.5 L" for the line above the list; "" with none listed. */
export function packagingKegsSummary(rows: PackagingKegRow[]): string {
  if (!rows.length) return ''
  const total = packagingKegsTotal(rows)
  const count = plural(rows.length, 'keg')
  return total === null ? count : `${count}, ${total} L`
}

/**
 * The kegs as the request carries them. Always a list, so what is on screen
 * is what is stored: none listed (or bottles) sends `[]`, which removes the
 * rows the batch had.
 */
export function packagingKegsPayload(
  type: PackagingPackageType,
  rows: PackagingKegRow[]
): BatchKegPayload[] {
  if (!packagingHasKegs(type)) return []
  return rows.map((row) => ({
    label: row.label.trim() || null,
    size_l: packagingNumber(row.size_l),
    volume_l: packagingNumber(row.volume_l),
  }))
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
): { form: PackagingForm; raw: PackagingRaw; kegs: PackagingKegRow[] } {
  const b = batch ?? {}
  return {
    kegs: packagingKegsFromBatch(batch),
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
    return tx('Leave this empty if you do not know yet -- the calendar only shows a date you have actually recorded.')
  }
  return method === 'priming'
    ? tx('Suggested: {0} days after packaging, which is how long bottles usually need warm. Change it to whatever you expect.', [days])
    : tx('Suggested: {0} days after packaging, which is how long a keg usually needs at pressure. Change it to whatever you expect.', [days])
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

/**
 * The body of `POST /batches/{id}/package`. For a kegged batch that lists its
 * kegs the packaged volume is their sum, whatever the box last held.
 */
export function packagingPayload(
  form: PackagingForm,
  raw: PackagingRaw,
  kegs: PackagingKegRow[] = []
): BatchPackagePayload {
  const method = form.carbonation_method === '' ? null : form.carbonation_method
  return {
    packaging_date: form.packaging_date || null,
    package_type: form.package_type === '' ? null : form.package_type,
    packaged_volume_l: packagingTotalFromKegs(form.package_type, kegs)
      ? packagingKegsTotal(kegs)
      : packagingNumber(raw.packaged_volume_l),
    kegs: packagingKegsPayload(form.package_type, kegs),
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
