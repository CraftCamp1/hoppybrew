/**
 * Small helpers of the shared recipes pages (docs/shared-recipes.md).
 * Nothing here touches Vue or the network.
 */
import type { WaterProfile } from '@/types/recipe'
import type { SharedMash, SharedWater } from '@/types/sharedRecipe'

const LICENCES: Record<string, { label: string; url: string }> = {
  'CC-BY-4.0': { label: 'CC BY 4.0', url: 'https://creativecommons.org/licenses/by/4.0/' },
}

/** A licence as it is written, with the page that explains it if known. */
export function sharedLicence(id: string | null | undefined): { label: string; url: string | null } | null {
  if (!id) return null
  return LICENCES[id] ?? { label: id, url: null }
}

/**
 * An address that came with a recipe, or null when it is not a web page. The
 * server checks it as well; a `javascript:` link must never reach an `href`.
 */
export function webAddress(url: string | null | undefined): string | null {
  return url && /^https:\/\//i.test(url) ? url : null
}

/** What `MashBlock` draws. */
export interface MashSteps {
  name?: string
  steps: Array<{ name?: string; type?: string; step_temp?: number; step_time?: number }>
}

/** A shared recipe's mash, as `MashBlock` draws one. */
export function sharedMashProfile(mash: SharedMash | null | undefined): MashSteps | null {
  if (!mash?.steps?.length) return null
  return {
    name: mash.name || undefined,
    steps: mash.steps.map((step) => ({
      name: step.name,
      type: step.type || undefined,
      step_temp: step.temperature_c,
      step_time: step.time_min,
    })),
  }
}

/** A shared recipe's water, as `WaterBlock` draws it: a list of profiles. */
export function sharedWaterProfiles(water: SharedWater | null | undefined): WaterProfile[] {
  if (!water || !Object.values(water).some((value) => typeof value === 'number')) return []
  const ppm = (value: number | null | undefined) => value ?? undefined
  return [
    {
      name: 'Suggested water',
      calcium: ppm(water.calcium_ppm),
      magnesium: ppm(water.magnesium_ppm),
      sodium: ppm(water.sodium_ppm),
      chloride: ppm(water.chloride_ppm),
      sulfate: ppm(water.sulfate_ppm),
      bicarbonate: ppm(water.bicarbonate_ppm),
    },
  ]
}
