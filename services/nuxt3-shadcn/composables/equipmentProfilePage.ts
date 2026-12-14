/**
 * Pure helpers of the Equipment Profiles page (pages/profiles/equipment/):
 * the row it lists, the new-profile form's starting values, and the figures
 * a card prints. Extracted from the page (#66) with the logic unchanged.
 *
 * The names carry `equipment`, because the top level of composables/ is
 * auto-imported and `litres` / `percent` would be too generic to share.
 */
import type { EquipmentMeasured } from '@/composables/brewVolumes'
import { blankNumbersToNull } from '@/lib/blankNumbers'
import { pickWriteFields } from '@/composables/writePayload'

export interface EquipmentProfileRow {
  id: number
  name: string
  notes?: string
  // A whole number: the API takes an integer, so "v1.0" was a 422 (#626).
  version?: number | null

  // What the vessel holds (#451). The defining number of a pot: a 70 L
  // kettle takes up to 70 L, whatever size batch goes in it. `batch_size`,
  // `boil_size` and `boil_time` used to live here and described the recipe,
  // which is what made this page list 40 near-identical copies of 5 pots.
  max_volume: number | null
  tun_volume: number | null

  // Loss calculations
  trub_chiller_loss: number
  lauter_deadspace: number
  top_up_water: number
  top_up_kettle: number

  // Efficiency
  hop_utilization: number
  brewhouse_efficiency?: number | null
  mash_efficiency?: number | null
  calc_boil_volume: boolean

  // Physical properties
  tun_weight: number
  tun_specific_heat: number
  evap_rate: number

  // Display settings
  display_tun_volume?: string
  display_tun_weight?: string
  display_tun_specific_heat?: string
  display_top_up_water?: string
  display_top_up_kettle?: string
  display_trub_chiller_loss?: string
  display_lauter_deadspace?: string

  // What brews on this gear actually measured (#457): read-only, worked out
  // by the server from the brew-day volumes of recent batches on it. Not a
  // setting: the saves leave it out (pickWriteFields), the server takes none.
  measured_from_brews?: EquipmentMeasured
}

/** The new-profile form as it opens, and as it is reset after a create. */
export const newEquipmentProfileForm = (): Partial<EquipmentProfileRow> => ({
  name: '',
  notes: '',
  max_volume: null,
  tun_volume: 30,
  trub_chiller_loss: 1.3,
  lauter_deadspace: 2.5,
  top_up_water: 0,
  top_up_kettle: 0,
  hop_utilization: 100,
  calc_boil_volume: true,
  tun_weight: 5,
  tun_specific_heat: 0.38,
  evap_rate: 8,
})

/**
 * The number boxes of the new-profile and edit forms. A box that was cleared
 * holds "", and is sent as null -- "not set" -- rather than refused (#626).
 */
export const EQUIPMENT_NUMBER_KEYS = [
  'version',
  'max_volume',
  'tun_volume',
  'trub_chiller_loss',
  'lauter_deadspace',
  'top_up_water',
  'top_up_kettle',
  'hop_utilization',
  'brewhouse_efficiency',
  'mash_efficiency',
  'tun_weight',
  'tun_specific_heat',
  'evap_rate',
] as const satisfies readonly (keyof EquipmentProfileRow)[]

/**
 * What a create, an edit or a duplicate sends for `row`: the settings only
 * (not the id or the measured figures, #430), with empty number boxes as
 * null (#626).
 */
export const equipmentWriteBody = (row: Partial<EquipmentProfileRow>) =>
  pickWriteFields(
    blankNumbersToNull(row, EQUIPMENT_NUMBER_KEYS),
    'EquipmentProfileBase'
  )

/** The card's "Est. Efficiency": 75 % less half the losses, kept in 65-95. */
export const equipmentEstimatedEfficiency = (equipment: EquipmentProfileRow) => {
  const baseEfficiency = 75
  const lossAdjustment =
    (equipment.trub_chiller_loss + equipment.lauter_deadspace) * 0.5
  return Math.max(65, Math.min(95, baseEfficiency - lossAdjustment))
}

/**
 * The biggest batch this pot can finish, in litres (#451).
 *
 * Capacity is what the vessel holds; what comes out of it is less, by
 * whatever stays behind in the trub and the lauter dead space. So a 70 L
 * kettle with 1 L of trub loss gives at most 69 L of beer, and the number
 * worth telling a brewer is that one.
 *
 * Returns null when the capacity is unknown rather than inventing a number
 * from the losses alone -- a pot nobody has measured reads "not set".
 */
export const equipmentUsableVolume = (equipment: EquipmentProfileRow) => {
  if (equipment.max_volume === null || equipment.max_volume === undefined) {
    return null
  }
  const losses =
    (equipment.trub_chiller_loss || 0) + (equipment.lauter_deadspace || 0)
  return Math.max(0, equipment.max_volume - losses)
}

/** A number with at most one decimal, or a dash when there is none. */
export const equipmentLitres = (value: number | null | undefined) =>
  value === null || value === undefined
    ? '--'
    : `${Math.round(value * 10) / 10} L`

/** The same, as a percentage. A missing rate is "--", never 0. */
export const equipmentPercent = (
  value: number | null | undefined,
  suffix = ''
) =>
  value === null || value === undefined
    ? '--'
    : `${Math.round(value * 10) / 10}%${suffix}`
