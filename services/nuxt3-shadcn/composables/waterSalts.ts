/**
 * The salt bookkeeping behind the Water Adjust tab on the Tools page.
 *
 * This is the one piece of maths that stays in the browser (#428): it has no
 * backend counterpart. Extracted from pages/tools.vue (#66) unchanged, so it
 * can be tested on its own.
 */

import { tx } from '@/lib/translate'

/** The six ions the tab asks for, in ppm. */
export interface WaterIonProfile {
  calcium: number
  magnesium: number
  sodium: number
  chloride: number
  sulfate: number
  bicarbonate: number
}

/** The ions in the order the boxes appear, with the name the brewer reads. */
export const ION_LABELS = {
  calcium: tx('Calcium'),
  magnesium: tx('Magnesium'),
  sodium: tx('Sodium'),
  chloride: tx('Chloride'),
  sulfate: tx('Sulfate'),
  bicarbonate: tx('Bicarbonate'),
} as const

// Brewing salts molecular weights and ion contributions
export const BREWING_SALTS = {
  gypsum: {
    name: 'Gypsum (CaSO4·2H2O)',
    calcium: 23.3,
    sulfate: 55.8,
    mw: 172.2,
  },
  calcium_chloride: {
    name: 'Calcium Chloride (CaCl2)',
    calcium: 27.3,
    chloride: 48.0,
    mw: 147,
  },
  epsom: {
    name: 'Epsom Salt (MgSO4·7H2O)',
    magnesium: 9.9,
    sulfate: 39.0,
    mw: 246.5,
  },
  table_salt: {
    name: 'Table Salt (NaCl)',
    sodium: 39.3,
    chloride: 60.7,
    mw: 58.4,
  },
  baking_soda: {
    name: 'Baking Soda (NaHCO3)',
    sodium: 27.4,
    bicarbonate: 72.6,
    mw: 84,
  },
  chalk: { name: 'Chalk (CaCO3)', calcium: 40.0, bicarbonate: 0, mw: 100 },
}

export type BrewingSalts = typeof BREWING_SALTS

export interface WaterAdjustmentResult {
  /** Grams of each salt for the whole volume. */
  salts: { [key: string]: number }
  /** The water after those additions, in ppm. */
  finalWater: WaterIonProfile
}

/**
 * Salt additions that take `source` towards `target` in `volume` litres, and
 * the water they leave.
 */
export function computeWaterAdjustments(
  source: WaterIonProfile,
  target: WaterIonProfile,
  volume: number
): WaterAdjustmentResult {
  const salts = BREWING_SALTS
  const adjustments: { [key: string]: number } = {}
  const results = { ...source }

  // Calculate differences needed
  const deltaCa = target.calcium - source.calcium
  const deltaMg = target.magnesium - source.magnesium
  const deltaNa = target.sodium - source.sodium
  const deltaCl = target.chloride - source.chloride
  const deltaSO4 = target.sulfate - source.sulfate
  const deltaHCO3 = target.bicarbonate - source.bicarbonate

  // Initialize salt additions
  adjustments.gypsum = 0
  adjustments.calcium_chloride = 0
  adjustments.epsom = 0
  adjustments.table_salt = 0
  adjustments.baking_soda = 0

  // Calculate salt additions (simplified approach - prioritize gypsum for Ca+SO4, CaCl2 for Ca+Cl)
  if (deltaCa > 0 && deltaSO4 > 0) {
    // Use gypsum for calcium and sulfate
    const gypsumNeeded = Math.min(
      deltaCa / salts.gypsum.calcium,
      deltaSO4 / salts.gypsum.sulfate
    )
    adjustments.gypsum = gypsumNeeded * volume
    results.calcium += gypsumNeeded * salts.gypsum.calcium
    results.sulfate += gypsumNeeded * salts.gypsum.sulfate
  }

  // Remaining calcium needs
  const remainingCa = target.calcium - results.calcium
  if (remainingCa > 0 && deltaCl > 0) {
    const cacl2Needed = Math.min(
      remainingCa / salts.calcium_chloride.calcium,
      deltaCl / salts.calcium_chloride.chloride
    )
    adjustments.calcium_chloride = cacl2Needed * volume
    results.calcium += cacl2Needed * salts.calcium_chloride.calcium
    results.chloride += cacl2Needed * salts.calcium_chloride.chloride
  }

  // Magnesium adjustment
  if (deltaMg > 0) {
    adjustments.epsom = (deltaMg / salts.epsom.magnesium) * volume
    results.magnesium += deltaMg
    results.sulfate += (deltaMg / salts.epsom.magnesium) * salts.epsom.sulfate
  }

  // Sodium adjustment
  if (deltaNa > 0) {
    if (deltaHCO3 > 0) {
      // Prefer baking soda if bicarbonate is also needed
      const sodaNeeded = Math.min(
        deltaNa / salts.baking_soda.sodium,
        deltaHCO3 / salts.baking_soda.bicarbonate
      )
      adjustments.baking_soda = sodaNeeded * volume
      results.sodium += sodaNeeded * salts.baking_soda.sodium
      results.bicarbonate += sodaNeeded * salts.baking_soda.bicarbonate

      // Remaining sodium with table salt
      const remainingNa = target.sodium - results.sodium
      if (remainingNa > 0) {
        adjustments.table_salt = (remainingNa / salts.table_salt.sodium) * volume
        results.sodium += remainingNa
        results.chloride +=
          (remainingNa / salts.table_salt.sodium) * salts.table_salt.chloride
      }
    } else {
      adjustments.table_salt = (deltaNa / salts.table_salt.sodium) * volume
      results.sodium += deltaNa
      results.chloride +=
        (deltaNa / salts.table_salt.sodium) * salts.table_salt.chloride
    }
  }

  return {
    salts: adjustments,
    finalWater: results,
  }
}
